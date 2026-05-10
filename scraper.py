
def parse_file_size(text):
    """Extract file size in MB from text like 1.40GB, 743MB, 4.6GB."""
    import re
    match = re.search(r'([\d.]+)\s*(GB|MB)', text, re.IGNORECASE)
    if not match:
        return 0
    val = float(match.group(1))
    unit = match.group(2).upper()
    return val * 1024 if unit == 'GB' else val

import requests
from bs4 import BeautifulSoup
import re
import logging
import json

logger = logging.getLogger(__name__)
CONFIG_PATH = "config.json"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)

QUALITY_PATTERNS = [
    ("2160p", [r"2160p", r"4k", r"uhd"]),
    ("1080p", [r"1080p"]),
    ("720p", [r"720p"]),
    ("HDTV", [r"hdtv", r"pdtv"]),
]

MOVIE_QUALITY_PATTERNS = [
    ("2160p DV.HDR", [r"2160p.{0,30}dv.hdr", r"2160p.{0,30}hdr.dv", r"dv.hdr.{0,30}2160p"]),
    ("2160p DV",    [r"2160p.{0,20}\.dv[^.]", r"\.dv.{0,20}2160p"]),
    ("2160p HDR",   [r"2160p.{0,20}hdr", r"hdr.{0,20}2160p"]),
    ("2160p",       [r"2160p", r"4k", r"uhd"]),
    ("1080p",       [r"1080p"]),
    ("720p",        [r"720p"]),
]

MOVIE_QUALITY_ORDER = ["2160p DV.HDR", "2160p DV", "2160p HDR", "2160p", "1080p", "720p"]

HOST_KEYWORDS = ["rapidgator", "nitroflare", "uploadgig"]


# Common foreign language release tags to filter out
LANGUAGE_TAGS = [
    "french", "german", "spanish", "italian", "portuguese", "dutch",
    "russian", "turkish", "arabic", "hindi", "korean", "japanese",
    "chinese", "polish", "swedish", "norwegian", "danish", "finnish",
    "hebrew", "thai", "vietnamese", "romanian", "hungarian", "czech",
    "slovak", "greek", "dubbed", "multi.dubbed", "vf.", "vff.", "vostfr",
    "truefrench", "ger.", "fra.", "ita.", "esp.", "por.", "nl.", "nl.dubbed"
]

def is_foreign_release(title):
    """Check if a release title indicates a foreign language dub."""
    tl = title.lower().replace(".", " ").replace("-", " ")
    return any((" " + tag + " ") in (" " + tl + " ") or
               tl.endswith(" " + tag) or tl.startswith(tag + " ")
               for tag in LANGUAGE_TAGS)

def normalize_title(title):
    """Normalize a title for fuzzy matching - remove dots, dashes, underscores, lowercase."""
    import re
    title = title.lower()
    title = re.sub(r'[\.\-_]', ' ', title)
    title = re.sub(r"'", '', title)
    title = re.sub(r'\s+', ' ', title).strip()
    return title

def detect_quality(text):
    text_lower = text.lower()
    for quality, patterns in QUALITY_PATTERNS:
        for pattern in patterns:
            if re.search(pattern, text_lower):
                return quality
    return "unknown"

def detect_movie_quality(text):
    text_lower = text.lower()
    for quality, patterns in MOVIE_QUALITY_PATTERNS:
        for pattern in patterns:
            if re.search(pattern, text_lower):
                return quality
    return "unknown"

def detect_host(url):
    url_lower = url.lower()
    for host in HOST_KEYWORDS:
        if host in url_lower:
            return host
    return "other"

def get_host_rank(host, host_order):
    try:
        return host_order.index(host)
    except ValueError:
        return len(host_order)

def search_rlsbb(search_term, quality_order=None, host_priority=None, return_all=False):
    config = load_config()
    if quality_order is None:
        quality_order = config["quality_priority"]["order"]
    if host_priority is None:
        host_priority = config["host_priority"]

    host_order = host_priority.get("order", ["rapidgator", "nitroflare", "uploadgig", "other"])

    search_url = f"https://rlsbb.ru/?s={requests.utils.quote(search_term)}&submit=Find"
    logger.info(f"Searching rlsbb for: {search_term}")

    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        response = requests.get(search_url, headers=headers, timeout=15)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.error(f"Failed to reach rlsbb: {e}")
        return []

    soup = BeautifulSoup(response.text, "html.parser")

    # Find all post h1 titles on the page
    post_titles = []
    for h1 in soup.find_all("h1"):
        link = h1.find("a", href=True)
        if link and "rlsbb" in link.get("href", ""):
            post_titles.append(h1.get_text(strip=True))

    if not post_titles:
        logger.info(f"No results found for '{search_term}'")
        return []

    # Search results page contains full post content inline - no need to follow post links

    # Normalize search term for fuzzy matching
    norm_search = normalize_title(search_term)
    # Extract show name portion (before episode code) for title validation
    _search_show = re.split(r's\d{2}e\d{2}', norm_search)[0].strip()

    # Collect ALL versions across ALL posts on the page
    # Key insight: each post's paragraphs contain quality versions
    # We want the best version of each quality across all posts
    # Track best per quality: {quality: {file_size_mb, links, title, version_text}}
    best_per_quality = {}
    seen_urls = set()
    current_post_title = post_titles[0]
    post_title_idx = 0

    # Build a map of h1 positions to track which post each paragraph belongs to
    all_elements = soup.find_all(["h1", "p"])
    current_post_title = post_titles[0] if post_titles else ""
    best_per_quality = {}
    seen_urls = set()

    for elem in all_elements:
        if elem.name == "h1":
            link = elem.find("a", href=True)
            if link and "rlsbb" in link.get("href", ""):
                current_post_title = elem.get_text(strip=True)
            continue

        # It's a paragraph
        text = elem.get_text(strip=True)

        # Check if paragraph has its own <strong> release title
        # (multiple releases under one h1 - each has its own strong tag)
        strong = elem.find('strong')
        para_title = strong.get_text(strip=True) if strong else None
        if para_title and '-' in para_title and any(q in para_title.lower() for q in ['1080p','720p','2160p','4k','hevc','x265','x264','h264','h265','web','hdtv']):
            effective_title = para_title
        else:
            effective_title = current_post_title

        # Validate that effective_title actually matches the show we searched for
        _norm_effective = normalize_title(effective_title)
        if _search_show and _search_show not in _norm_effective:
            logger.debug(f"Title mismatch: '{effective_title}' does not match search '{search_term}' — skipping")
            continue

        # Skip P2P / Saved Versions releases early - don't let them block scene releases
        _skip = False
        if "[p2p]" in effective_title.lower():
            _skip = True
        else:
            try:
                with open("data/rbb_config.json") as _svf:
                    _rbb_cfg = json.load(_svf)
                _tl = effective_title.lower()
                for _scfg in _rbb_cfg.values():
                    _g = _scfg.get("group", "").lower()
                    _m = (_scfg.get("match_string", "") or "").lower()
                    if _g and _g in _tl and (not _m or _m in _tl):
                        _skip = True
                        break
            except Exception:
                pass
        if _skip:
            continue

        quality = detect_quality(text)
        if quality == "unknown":
            quality = detect_quality(effective_title)
        if quality == "unknown":
            continue

        # Get release group from effective title (per-paragraph or h1)
        post_group = effective_title.split("-")[-1].strip().lower() if "-" in effective_title else ""
        post_qual = ""
        for qk in ["2160p", "1080p", "720p"]:
            if qk in effective_title.lower():
                post_qual = qk
                break

        # Collect download links from this paragraph and nearby siblings
        links = []
        for a in elem.find_all("a", href=True):
            url = a.get("href", "")
            if any(h in url.lower() for h in HOST_KEYWORDS) and url not in seen_urls:
                # Validate link belongs to this release (group name in URL)
                ul = url.lower()
                # Also accept bare file ID URLs (no filename = no group to check against)
                bare_id = "." not in ul.split("/")[-1]
                group_match = not post_group or post_group in ul or bare_id
                if group_match:
                    seen_urls.add(url)
                    links.append({"host": detect_host(url), "url": url})

        nxt = elem.find_next_sibling()
        steps = 0
        local_seen = set(l["url"] for l in links)
        while nxt and steps < 5:
            nxt_text = nxt.get_text(strip=True)
            if nxt.name == "h1":
                break
            if nxt.name == "p" and detect_quality(nxt_text) != "unknown" and detect_quality(nxt_text) != quality:
                break
            for a in nxt.find_all("a", href=True):
                url = a.get("href", "")
                if any(h in url.lower() for h in HOST_KEYWORDS) and url not in seen_urls and url not in local_seen:
                    ul = url.lower()
                    bare_id = "." not in ul.split("/")[-1]
                    group_match = not post_group or post_group in ul or bare_id
                    if group_match:
                        seen_urls.add(url)
                        local_seen.add(url)
                        links.append({"host": detect_host(url), "url": url})
            nxt = nxt.find_next_sibling()
            steps += 1

        if not links:
            continue

        links.sort(key=lambda l: get_host_rank(l["host"], host_order))
        file_size = parse_file_size(text)

        # Use effective title quality as ground truth if available
        title_quality = detect_quality(effective_title)
        if title_quality != "unknown":
            quality = title_quality

        # If links contain higher quality than post title suggests, upgrade
        if links:
            for l in links:
                url_quality = detect_quality(l["url"])
                if url_quality != "unknown":
                    url_rank = quality_order.index(url_quality) if url_quality in quality_order else 99
                    cur_rank = quality_order.index(quality) if quality in quality_order else 99
                    if url_rank < cur_rank:  # lower index = higher quality
                        quality = url_quality
                        break

        # Keep this version if it is larger than what we have for this quality
        entry = {
            "title": effective_title,
            "version_text": text,
            "file_size_mb": file_size,
            "quality": quality,
            "links": links,
            "post_url": ""
        }
        if return_all:
            if quality not in best_per_quality:
                best_per_quality[quality] = []
            best_per_quality[quality].append(entry)
        elif quality not in best_per_quality or file_size > best_per_quality[quality]["file_size_mb"]:
            best_per_quality[quality] = entry

    if return_all:
        versions = [item for sublist in best_per_quality.values() for item in sublist]
    else:
        versions = list(best_per_quality.values())

    # Filter out foreign language releases
    config2 = load_config()
    if config2.get("filter_foreign_releases", True):
        before = len(versions)
        versions = [v for v in versions if not is_foreign_release(v.get("title", ""))]
        if len(versions) < before:
            logger.info(f"Filtered {before - len(versions)} foreign release(s)")

    # Filter out P2P releases - these are handled exclusively by the RBB/Saved Versions tracker
    before = len(versions)
    versions = [v for v in versions if "[p2p]" not in v.get("title", "").lower()]
    if len(versions) < before:
        logger.info(f"Filtered {before - len(versions)} P2P release(s) (handled by Saved Versions)")

    # Filter out Saved Versions groups (e.g. MeGusta HEVC) - handled by RBB tracker, not main queue
    try:
        with open("data/rbb_config.json") as _f:
            _rbb = json.load(_f)
        before = len(versions)
        def _is_sv_release(title):
            tl = title.lower()
            for _cfg in _rbb.values():
                _group = _cfg.get("group", "").lower()
                _match = _cfg.get("match_string", "") or ""
                _match = _match.lower()
                if _group and _group in tl:
                    if not _match or _match in tl:
                        return True
            return False
        versions = [v for v in versions if not _is_sv_release(v.get("title", ""))]
        if len(versions) < before:
            logger.info(f"Filtered {before - len(versions)} Saved Versions release(s)")
    except Exception:
        pass

    # Episode code verification - if search term contains SxxExx, ensure results match
    ep_match = re.search(r'(S\d{2}E\d{2})', search_term, re.IGNORECASE)
    if ep_match:
        ep_code = ep_match.group(1).upper()
        before = len(versions)
        def ep_ok(v):
            title = v.get("title", "").upper()
            # Check links too - URL may contain actual episode filename
            links = v.get("links", [])
            for l in links:
                url = l.get("url", "").upper()
                url_ep = re.search(r'S\d{2}E\d{2}', url)
                if url_ep and url_ep.group(0).upper() != ep_code:
                    return False  # URL explicitly has wrong episode
            # Check title
            title_ep = re.search(r'S\d{2}E\d{2}', title)
            if title_ep and title_ep.group(0).upper() != ep_code:
                return False  # Title has wrong episode
            return True
        versions = [v for v in versions if ep_ok(v)]
        if len(versions) < before:
            logger.info(f"Filtered {before - len(versions)} wrong-episode result(s) (wanted {ep_code})")

    # Sort by quality first, then by file size descending within same quality
    versions.sort(key=lambda v: (
        quality_order.index(v["quality"]) if v["quality"] in quality_order else 99,
        -v.get("file_size_mb", 0)
    ))
    logger.info(f"Found {len(versions)} version(s) for '{search_term}'")
    return versions


def search_rlsbb_movies(search_term, host_priority=None):
    """Search rlsbb for movies - one result per post, each with its own links."""
    config = load_config()
    if host_priority is None:
        host_priority = config["host_priority"]
    host_order = host_priority.get("order", ["rapidgator", "nitroflare", "uploadgig", "other"])

    search_url = f"https://rlsbb.ru/?s={requests.utils.quote(search_term)}&submit=Find"
    logger.info(f"Searching rlsbb for movie: {search_term}")
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}

    try:
        response = requests.get(search_url, headers=headers, timeout=15)
        response.raise_for_status()
    except requests.RequestException as e:
        logger.error(f"Failed to reach rlsbb: {e}")
        return []

    soup = BeautifulSoup(response.text, "html.parser")

    # Build posts: each h1 starts a new post, collect its paragraphs
    posts = []
    current_post = None
    for elem in soup.find_all(["h1", "p"]):
        if elem.name == "h1":
            link = elem.find("a", href=True)
            if link and "rlsbb" in link.get("href", ""):
                current_post = {"title": elem.get_text(strip=True), "paragraphs": []}
                posts.append(current_post)
        elif current_post is not None:
            current_post["paragraphs"].append(elem)

    results = []
    for post in posts:
        post_title = post["title"]
        paras = post["paragraphs"]

        # Get quality from post title (most reliable)
        quality = detect_movie_quality(post_title)
        if quality == "unknown":
            for para in paras:
                q = detect_movie_quality(para.get_text(strip=True))
                if q != "unknown":
                    quality = q
                    break
        if quality == "unknown":
            continue

        # Get file size - find the largest mentioned in this post
        file_size = 0
        for para in paras:
            s = parse_file_size(para.get_text(strip=True))
            if s > file_size:
                file_size = s

        # Extract group name and quality from post title to match correct links
        group_name = post_title.split("-")[-1].strip().lower() if "-" in post_title else ""
        qual_str = ""
        for qk in ["2160p", "1080p", "720p"]:
            if qk in post_title.lower():
                qual_str = qk
                break

        def link_matches(url):
            ul = url.lower()
            if group_name and group_name not in ul:
                return False
            if qual_str and qual_str not in ul:
                return False
            return True

        # Collect links matching both group name and quality
        post_links = []
        seen_in_post = set()
        for para in paras:
            for a in para.find_all("a", href=True):
                url = a.get("href", "")
                if any(h in url.lower() for h in HOST_KEYWORDS) and url not in seen_in_post:
                    if link_matches(url):
                        seen_in_post.add(url)
                        post_links.append({"host": detect_host(url), "url": url})

        if not post_links:
            # Fallback: match group name only
            for para in paras:
                for a in para.find_all("a", href=True):
                    url = a.get("href", "")
                    if any(h in url.lower() for h in HOST_KEYWORDS) and url not in seen_in_post:
                        if not group_name or group_name in url.lower():
                            seen_in_post.add(url)
                            post_links.append({"host": detect_host(url), "url": url})

        if not post_links:
            # Final fallback: all links in post
            for para in paras:
                for a in para.find_all("a", href=True):
                    url = a.get("href", "")
                    if any(h in url.lower() for h in HOST_KEYWORDS) and url not in seen_in_post:
                        seen_in_post.add(url)
                        post_links.append({"host": detect_host(url), "url": url})

        if not post_links:
            continue

        post_links.sort(key=lambda l: get_host_rank(l["host"], host_order))

        results.append({
            "title": post_title,
            "file_size_mb": file_size,
            "quality": quality,
            "links": post_links
        })

    # Sort by quality priority, then size
    results.sort(key=lambda v: (
        MOVIE_QUALITY_ORDER.index(v["quality"]) if v["quality"] in MOVIE_QUALITY_ORDER else 99,
        -v.get("file_size_mb", 0)
    ))
    logger.info(f"Found {len(results)} movie result(s) for '{search_term}'")
    return results


def get_best_result(search_term):
    results = search_rlsbb(search_term)
    return results[0] if results else None
