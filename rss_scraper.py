"""
rss_scraper.py — RSS-based release detection for DDLBot.

Polls https://rlsbb.ru/feed/ and converts feed items into the same
data structure that search_rlsbb() returns, so all existing filtering
and selection logic in scheduler.py is reused unchanged.

The RSS replaces the initial rlsbb page-scrape for first-release detection.
Upgrade monitoring, quality fallback, and RBB saved versions all continue
to work exactly as before.
"""

import re
import json
import logging
import os
from datetime import datetime, timedelta

import requests
from scraper import (
    detect_quality, detect_host, get_host_rank,
    is_foreign_release, normalize_title,
    parse_file_size, HOST_KEYWORDS, load_config
)

logger = logging.getLogger(__name__)

RSS_URL = "https://rlsbb.ru/feed/"
STATE_PATH = "data/rss_state.json"
MAX_GUIDS = 300
# How long to keep re-checking a GUID before marking it fully processed.
# Covers the case where rlsbb updates a post with more groups after initial publish.
GUID_RECHECK_HOURS = 3


# ---------------------------------------------------------------------------
# State management
# ---------------------------------------------------------------------------

def _load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {"processed": {}, "last_poll": None}


def _save_state(state):
    os.makedirs("data", exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def _is_fully_processed(state, guid):
    """A GUID is fully processed only after GUID_RECHECK_HOURS have elapsed."""
    entry = state.get("processed", {}).get(guid)
    if not entry:
        return False
    first_seen = datetime.fromisoformat(entry["first_seen"])
    return (datetime.now() - first_seen).total_seconds() > GUID_RECHECK_HOURS * 3600


def _mark_seen(state, guid):
    processed = state.setdefault("processed", {})
    if guid not in processed:
        processed[guid] = {"first_seen": datetime.now().isoformat()}
    # Prune old entries
    if len(processed) > MAX_GUIDS:
        sorted_guids = sorted(processed.items(), key=lambda x: x[1]["first_seen"])
        for old_guid, _ in sorted_guids[:len(processed) - MAX_GUIDS]:
            del processed[old_guid]


# ---------------------------------------------------------------------------
# Feed fetching and parsing
# ---------------------------------------------------------------------------

def _fetch_feed():
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/120.0.0.0 Safari/537.36"
    }
    try:
        resp = requests.get(RSS_URL, headers=headers, timeout=15)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        logger.error(f"RSS fetch failed: {e}")
        return None


def _parse_feed(xml_text):
    """
    Parse RSS XML and return list of dicts:
      {guid, title, pub_date, category, content}
    """
    items = []
    # Split on <item> boundaries
    raw_items = re.findall(r'<item>(.*?)</item>', xml_text, re.DOTALL)
    for raw in raw_items:
        guid_m = re.search(r'<guid[^>]*>(.*?)</guid>', raw, re.DOTALL)
        title_m = re.search(r'<title>(.*?)</title>', raw, re.DOTALL)
        cat_m = re.search(r'<category><!\[CDATA\[(.*?)\]\]></category>', raw, re.DOTALL)
        content_m = re.search(r'<content:encoded><!\[CDATA\[(.*?)\]\]></content:encoded>', raw, re.DOTALL)
        pub_m = re.search(r'<pubDate>(.*?)</pubDate>', raw, re.DOTALL)

        if not guid_m or not title_m:
            continue

        items.append({
            "guid": guid_m.group(1).strip(),
            "title": title_m.group(1).strip(),
            "category": cat_m.group(1).strip() if cat_m else "",
            "content": content_m.group(1) if content_m else "",
            "pub_date": pub_m.group(1).strip() if pub_m else "",
        })
    return items


# ---------------------------------------------------------------------------
# Release extraction from a feed item
# ---------------------------------------------------------------------------

def _extract_releases(content_html, feed_title=None):
    """
    Extract all {release_name, links, file_size_mb, quality} entries
    from the HTML content of a single RSS item.

    Handles two rlsbb post formats:
    1. Multi-release posts: each block starts with <strong>Release Name:</strong>
    2. Single-release posts: release name is in a <strong> tag inline,
       or we fall back to using the feed item title directly.
    """
    config = load_config()
    host_order = config.get("host_priority", {}).get(
        "order", ["rapidgator", "nitroflare", "uploadgig", "other"]
    )

    releases = []
    size_pattern = re.compile(r'([\d.]+)\s*(GB|MB)', re.IGNORECASE)

    # Build rls-id → [links] map (covers multi-release posts)
    link_pattern = re.compile(
        r'class="host-(rapidgator|nitroflare|uploadgig)[^"]*rls-id-(\d+)[^"]*"\s+href="([^"]+)"',
        re.IGNORECASE
    )
    rls_id_links = {}
    for m in link_pattern.finditer(content_html):
        host = m.group(1).lower()
        rls_id = m.group(2)
        url = m.group(3)
        rls_id_links.setdefault(rls_id, []).append({"host": host, "url": url})

    # All host links (covers single-release posts without rls-id)
    bare_link_pattern = re.compile(
        r'class="host-(rapidgator|nitroflare|uploadgig)[^"]*"\s+href="([^"]+)"',
        re.IGNORECASE
    )

    # --- Format 1: multi-release blocks starting with <strong>Release Name:</strong> ---
    blocks = re.split(r'<strong>Release Name:</strong>', content_html)

    if len(blocks) > 1:
        for block in blocks[1:]:
            rn_m = re.match(r'\s*([\w\.\-]+)', block)
            if not rn_m:
                continue
            release_name = rn_m.group(1).strip()
            quality = detect_quality(release_name)
            if quality == "unknown":
                continue

            block_rls_ids = re.findall(r'rls-id-(\d+)', block)
            links = []
            seen_urls = set()

            if block_rls_ids:
                primary_id = block_rls_ids[0]
                for l in rls_id_links.get(primary_id, []):
                    if l["url"] not in seen_urls:
                        seen_urls.add(l["url"])
                        links.append(l)
            else:
                for m in bare_link_pattern.finditer(block[:2000]):
                    host = m.group(1).lower()
                    url = m.group(2)
                    if url not in seen_urls and any(k in url.lower() for k in HOST_KEYWORDS):
                        seen_urls.add(url)
                        links.append({"host": host, "url": url})

            if not links:
                continue

            links.sort(key=lambda l: get_host_rank(l["host"], host_order))
            size_m = size_pattern.search(block[:500])
            file_size_mb = 0
            if size_m:
                val = float(size_m.group(1))
                unit = size_m.group(2).upper()
                file_size_mb = val * 1024 if unit == "GB" else val

            releases.append({
                "title": release_name,
                "quality": quality,
                "file_size_mb": file_size_mb,
                "links": links,
                "post_url": "",
                "version_text": "",
            })

    # --- Format 2: single-release posts (no Release Name: prefix) ---
    # Look for <strong>Show.S01E01.Quality.etc-GROUP</strong> pattern
    if not releases:
        strong_pattern = re.compile(r'<strong>([\w\.\-]{10,})</strong>', re.IGNORECASE)
        for sm in strong_pattern.finditer(content_html):
            candidate = sm.group(1).strip()
            quality = detect_quality(candidate)
            if quality == "unknown":
                continue
            # Must look like a scene release name (contains dots and a group)
            if candidate.count('.') < 3:
                continue

            # Collect all host links from the full content
            links = []
            seen_urls = set()

            # Try rls-id links first
            if rls_id_links:
                for rls_id, rls_links in rls_id_links.items():
                    for l in rls_links:
                        if l["url"] not in seen_urls:
                            seen_urls.add(l["url"])
                            links.append(l)
            else:
                for m in bare_link_pattern.finditer(content_html):
                    host = m.group(1).lower()
                    url = m.group(2)
                    if url not in seen_urls and any(k in url.lower() for k in HOST_KEYWORDS):
                        seen_urls.add(url)
                        links.append({"host": host, "url": url})

            if not links:
                continue

            links.sort(key=lambda l: get_host_rank(l["host"], host_order))
            size_m = size_pattern.search(content_html)
            file_size_mb = 0
            if size_m:
                val = float(size_m.group(1))
                unit = size_m.group(2).upper()
                file_size_mb = val * 1024 if unit == "GB" else val

            releases.append({
                "title": candidate,
                "quality": quality,
                "file_size_mb": file_size_mb,
                "links": links,
                "post_url": "",
                "version_text": "",
            })
            break  # Only one release in this format

    # --- Format 3: last resort — use feed item title as release name ---
    if not releases and feed_title:
        quality = detect_quality(feed_title)
        if quality != "unknown":
            links = []
            seen_urls = set()
            if rls_id_links:
                for rls_links in rls_id_links.values():
                    for l in rls_links:
                        if l["url"] not in seen_urls:
                            seen_urls.add(l["url"])
                            links.append(l)
            else:
                for m in bare_link_pattern.finditer(content_html):
                    host = m.group(1).lower()
                    url = m.group(2)
                    if url not in seen_urls and any(k in url.lower() for k in HOST_KEYWORDS):
                        seen_urls.add(url)
                        links.append({"host": host, "url": url})

            if links:
                links.sort(key=lambda l: get_host_rank(l["host"], host_order))
                # Convert feed title to release name format (spaces → dots)
                release_name = feed_title.replace(" ", ".")
                size_m = size_pattern.search(content_html)
                file_size_mb = 0
                if size_m:
                    val = float(size_m.group(1))
                    unit = size_m.group(2).upper()
                    file_size_mb = val * 1024 if unit == "GB" else val
                releases.append({
                    "title": release_name,
                    "quality": quality,
                    "file_size_mb": file_size_mb,
                    "links": links,
                    "post_url": "",
                    "version_text": "",
                })

    return releases


# ---------------------------------------------------------------------------
# Show matching
# ---------------------------------------------------------------------------

def _match_show(release_name, show_schedules):
    """
    Try to match a release name to a tracked show + episode.
    Returns (show_name, season, episode) or None.
    """
    # Extract episode code from release name
    ep_m = re.search(r'[Ss](\d{2})[Ee](\d{2})', release_name)
    if not ep_m:
        return None
    season = int(ep_m.group(1))
    episode = int(ep_m.group(2))

    # Extract show name portion (everything before the episode code)
    show_part = release_name[:ep_m.start()]
    norm_release_show = normalize_title(show_part)

    for show_name, cfg in show_schedules.items():
        if cfg.get("status") in ("hiatus", "ended"):
            continue
        if cfg.get("paused"):
            continue

        # Try matching against show name and search alias
        candidates = [show_name]
        alias = cfg.get("search_alias")
        if alias:
            candidates.append(alias)

        for candidate in candidates:
            norm_candidate = normalize_title(candidate)
            # Allow partial match — release names abbreviate show names
            # e.g. "last week tonight" matches "last week tonight with john oliver"
            candidate_words = norm_candidate.split()
            release_words = norm_release_show.split()
            # Check if all candidate words appear in the release show part
            # OR if all release show words appear in the candidate
            if (all(w in release_words for w in candidate_words) or
                    all(w in candidate_words for w in release_words)):
                return (show_name, season, episode)

    return None


# ---------------------------------------------------------------------------
# Main public function: poll RSS and return results per show/episode
# ---------------------------------------------------------------------------

def poll_rss_for_show(search_term):
    """
    Poll the RSS feed and return results in the same format as search_rlsbb().

    search_term: e.g. "The Rookie S08E18" or "Last Week Tonight S12E10"

    Returns list of {title, quality, file_size_mb, links, post_url, version_text}
    sorted by quality then file size, with all existing filters applied.
    Same return format as search_rlsbb().
    """
    config = load_config()
    quality_order = config["quality_priority"]["order"]

    # Parse search term to get show name + episode
    ep_m = re.search(r'[Ss](\d{2})[Ee](\d{2})', search_term)
    if not ep_m:
        logger.warning(f"RSS: can't parse episode from search term: {search_term}")
        return []

    target_season = int(ep_m.group(1))
    target_episode = int(ep_m.group(2))
    ep_code = f"S{target_season:02d}E{target_episode:02d}"
    show_part = search_term[:ep_m.start()].strip()
    norm_show = normalize_title(show_part)

    xml = _fetch_feed()
    if not xml:
        return []

    feed_items = _parse_feed(xml)
    state = _load_state()

    matched_releases = []

    for item in feed_items:
        # Only TV shows
        if "TV Show" not in item["category"]:
            continue

        guid = item["guid"]

        # Skip fully processed GUIDs
        if _is_fully_processed(state, guid):
            continue

        # Mark as seen (for recheck window tracking)
        _mark_seen(state, guid)

        # Quick pre-filter: does the feed item title contain the episode code?
        item_title_norm = normalize_title(item["title"])
        ep_code_norm = ep_code.lower().replace("s0", "s").replace("e0", "e")

        # Check episode code in item title (handles S08E18 format)
        if ep_code.lower() not in item_title_norm and ep_code_norm not in item_title_norm:
            continue

        # Check show name match in item title
        show_words = norm_show.split()
        if not all(w in item_title_norm for w in show_words):
            # Try partial — at least half the words
            matching = sum(1 for w in show_words if w in item_title_norm)
            if matching < max(1, len(show_words) // 2):
                continue

        # Extract all releases from this feed item
        releases = _extract_releases(item["content"], feed_title=item["title"])

        for r in releases:
            title = r["title"]

            # Must contain the episode code
            if ep_code.lower() not in title.lower():
                continue

            # Foreign language filter
            if is_foreign_release(title):
                logger.debug(f"RSS: filtered foreign release: {title}")
                continue

            # P2P filter
            if "[p2p]" in title.lower():
                logger.debug(f"RSS: filtered P2P release: {title}")
                continue

            # Saved versions filter
            if _is_saved_versions_release(title):
                logger.debug(f"RSS: filtered saved versions release: {title}")
                continue

            # Quality must be known
            if r["quality"] == "unknown":
                continue

            matched_releases.append(r)

    _save_state(state)

    if not matched_releases:
        logger.info(f"RSS: no results for '{search_term}'")
        return []

    # Deduplicate by title
    seen_titles = set()
    deduped = []
    for r in matched_releases:
        if r["title"] not in seen_titles:
            seen_titles.add(r["title"])
            deduped.append(r)

    # Sort by quality then file size
    deduped.sort(key=lambda v: (
        quality_order.index(v["quality"]) if v["quality"] in quality_order else 99,
        -v.get("file_size_mb", 0)
    ))

    logger.info(f"RSS: found {len(deduped)} release(s) for '{search_term}'")
    return deduped


def _is_saved_versions_release(title):
    """Check if title matches a saved versions (RBB tracker) config."""
    try:
        with open("data/rbb_config.json") as f:
            rbb = json.load(f)
        tl = title.lower()
        for cfg in rbb.values():
            group = cfg.get("group", "").lower()
            match_str = (cfg.get("match_string", "") or "").lower()
            if group and group in tl:
                if not match_str or match_str in tl:
                    return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# RSS poll for saved versions (RBB tracker path)
# ---------------------------------------------------------------------------

def poll_rss_for_saved_versions(show_name, search_term, rbb_config):
    """
    Poll RSS feed for a saved versions release (e.g. MeGusta HEVC).

    rbb_config: dict with keys: group, match_string, match_quality, dest_base

    Returns best matching release dict or None.
    """
    config = load_config()
    host_order = config.get("host_priority", {}).get(
        "order", ["rapidgator", "nitroflare", "uploadgig", "other"]
    )

    ep_m = re.search(r'[Ss](\d{2})[Ee](\d{2})', search_term)
    if not ep_m:
        return None

    ep_code = f"S{int(ep_m.group(1)):02d}E{int(ep_m.group(2)):02d}"
    group = (rbb_config.get("group", "") or "").lower()
    match_str = (rbb_config.get("match_string", "") or "").lower()
    match_quality = rbb_config.get("match_quality", "")

    xml = _fetch_feed()
    if not xml:
        return None

    feed_items = _parse_feed(xml)

    for item in feed_items:
        if "TV Show" not in item["category"]:
            continue
        if ep_code.lower() not in normalize_title(item["title"]):
            continue

        releases = _extract_releases(item["content"], feed_title=item["title"])
        for r in releases:
            title = r["title"]
            tl = title.lower()

            if ep_code.lower() not in tl:
                continue
            if group and group not in tl:
                continue
            if match_str and match_str not in tl:
                continue
            if match_quality and match_quality.lower() not in tl:
                continue
            if is_foreign_release(title):
                continue

            logger.info(f"RSS saved versions: found {title} for {show_name} {ep_code}")
            return r

    return None


# ---------------------------------------------------------------------------
# Convenience: check if RSS has anything new (for scheduler integration)
# ---------------------------------------------------------------------------

def get_rss_last_poll():
    state = _load_state()
    return state.get("last_poll")


def update_rss_last_poll():
    state = _load_state()
    state["last_poll"] = datetime.now().isoformat()
    _save_state(state)
