"""
Wrestling Module — Auto-scans rlsbb for WWE and AEW releases.
Shows: Raw (Tue 7am), NXT (Wed 7:15am), Dynamite (Thu 7:30am), SmackDown (Sat 7am)
PPVs: Sun+Mon 7:30am, manually configured with expected dates.
Quality: auto-downgrade to 720p if >10GB.
"""

import json
import os
import logging
from datetime import datetime, timedelta, date

logger = logging.getLogger(__name__)

CONFIG_PATH = "data/wrestling_config.json"
SCAN_PATH = "data/wrestling_scan.json"

SIZE_THRESHOLD_GB = 10  # Auto-downgrade to 720p if above this

DEFAULT_CONFIG = {
    "size_threshold_gb": 10,
    "shows": {
        "WWE Raw": {"enabled": True, "search": "WWE Raw 2026", "promotion": "WWE", "pref_groups": ["KYR", "NiGHTNiNJAS"]},
        "WWE SmackDown": {"enabled": True, "search": "WWE SmackDown 2026", "promotion": "WWE", "pref_groups": ["KYR", "NiGHTNiNJAS"]},
        "WWE NXT": {"enabled": True, "search": "WWE NXT 2026", "promotion": "WWE", "pref_groups": ["KYR", "NiGHTNiNJAS"]},
        "AEW Dynamite": {"enabled": True, "search": "AEW Dynamite 2026", "promotion": "AEW", "pref_groups": ["HEEL", "RAAWWW"]},
    },
    "ppvs": {
        "WWE": [],
        "AEW": []
    }
}


def search_rlsbb_wrestling(search_term):
    """
    Wrestling-specific rlsbb search — bypasses main scraper's title validation,
    P2P filters, and SV filters which are irrelevant for wrestling.
    Returns all results with quality and file size.
    """
    import requests
    import re
    from bs4 import BeautifulSoup

    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    url = f"https://rlsbb.ru/?s={requests.utils.quote(search_term)}&submit=Find"

    try:
        r = requests.get(url, headers=headers, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
    except Exception as e:
        logger.warning(f"Wrestling rlsbb search failed for '{search_term}': {e}")
        return []

    HOST_KEYWORDS = ["rapidgator", "nitroflare", "uploadgig", "filefox"]
    results = []
    seen_titles = set()

    def detect_quality(text):
        tl = text.lower()
        if "2160p" in tl or "4k" in tl: return "2160p"
        if "1080p" in tl: return "1080p"
        if "720p" in tl: return "720p"
        return "unknown"

    def parse_size(text):
        m = re.search(r'([\d.]+)\s*(GB|MB)', text, re.IGNORECASE)
        if not m: return 0
        val = float(m.group(1))
        return val * 1024 if m.group(2).upper() == "GB" else val

    for p in soup.find_all("p"):
        strong = p.find("strong")
        if not strong:
            continue
        title = strong.get_text(strip=True)
        if not title or title in seen_titles:
            continue
        quality = detect_quality(title)
        if quality == "unknown":
            continue
        text = p.get_text(strip=True)
        size_mb = parse_size(text)
        links = []
        for a in p.find_all("a", href=True):
            href = a.get("href", "")
            if any(h in href.lower() for h in HOST_KEYWORDS):
                host = next((h for h in HOST_KEYWORDS if h in href.lower()), "unknown")
                links.append({"host": host, "url": href})
        if not links:
            continue
        # Sort by host preference: rapidgator > nitroflare > others
        host_order = ["rapidgator", "nitroflare", "uploadgig", "filefox"]
        links.sort(key=lambda l: host_order.index(l["host"]) if l["host"] in host_order else 99)
        seen_titles.add(title)
        results.append({
            "title": title,
            "quality": quality,
            "file_size_mb": size_mb,
            "links": links
        })

    return results
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except:
        save_wrestling_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG


def load_wrestling_config():
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except:
        save_wrestling_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG


def save_wrestling_config(cfg):
    os.makedirs("data", exist_ok=True)
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


def load_wrestling_scan():
    try:
        with open(SCAN_PATH) as f:
            return json.load(f)
    except:
        return {}


def save_wrestling_scan(scan):
    with open(SCAN_PATH, "w") as f:
        json.dump(scan, f, indent=2)


def is_ppv(title):
    """Detect if a result is a PPV event."""
    ppv_keywords = ["wrestlemania", "summerslam", "royal rumble", "survivor series",
                   "elimination chamber", "money in the bank", "backlash", "clash",
                   "night of champions", "hell in a cell", "tlc", "payback",
                   "double or nothing", "all out", "full gear", "revolution",
                   "forbidden door", "dynasty", "all in", "wembley", "ppv"]
    title_lower = title.lower()
    return any(kw in title_lower for kw in ppv_keywords)


def get_best_wrestling_result(results, pref_groups, threshold_gb):
    """
    Pick best result — always prefer newest episode:
    1. Find newest episode date
    2. For that date: try 1080p ≤ threshold, then 720p
    3. If nothing works for newest date, try previous date
    4. Last resort: any 1080p regardless of size
    """
    import re
    threshold_mb = threshold_gb * 1000
    allowed_qualities = ["1080p", "720p"]

    results = [r for r in results if r.get("quality") in allowed_qualities]
    if not results:
        return None

    def extract_date(r):
        m = re.search(r'(\d{4})\.(\d{2})\.(\d{2})', r.get("title", ""))
        return int(f"{m.group(1)}{m.group(2)}{m.group(3)}") if m else 0

    def group_rank(r, groups):
        title = r.get("title", "").upper()
        for i, g in enumerate(groups):
            if g.upper() in title:
                return i
        return len(groups)

    # Get all unique dates sorted newest first
    dates = sorted(set(extract_date(r) for r in results if extract_date(r) > 0), reverse=True)

    if dates:
        for date in dates[:3]:  # Try up to 3 most recent dates
            date_results = [r for r in results if extract_date(r) == date]

            # Try 1080p under threshold for this date
            hd = [r for r in date_results if r.get("quality") == "1080p" and r.get("file_size_mb", 0) <= threshold_mb]
            if hd:
                hd.sort(key=lambda r: group_rank(r, pref_groups))
                return hd[0]

            # Try 720p for this date
            sd = [r for r in date_results if r.get("quality") == "720p"]
            if sd:
                sd.sort(key=lambda r: group_rank(r, pref_groups))
                return sd[0]
    else:
        # No date in titles (e.g. PPVs) — pick best by quality and group
        # Exclude pre/post/countdown shows unless nothing else available
        filler_keywords = ["countdown", "pre.show", "post.show", "kickoff", "pre-show"]
        def is_filler(r):
            tl = r.get("title", "").lower()
            return any(k in tl for k in filler_keywords)

        main_results = [r for r in results if not is_filler(r)]
        pool = main_results if main_results else results

        hd = [r for r in pool if r.get("quality") == "1080p" and r.get("file_size_mb", 0) <= threshold_mb]
        if not hd:
            hd = [r for r in pool if r.get("quality") == "1080p"]
        if hd:
            hd.sort(key=lambda r: group_rank(r, pref_groups))
            return hd[0]
        sd = [r for r in pool if r.get("quality") == "720p"]
        if sd:
            def sd_rank(r):
                tl = r.get("title", "").lower()
                multi = 1 if "multi" in tl or "dubbed" in tl else 0
                return (group_rank(r, pref_groups), multi, -r.get("file_size_mb", 0))
            sd.sort(key=sd_rank)
            return sd[0]

    return None  # Nothing suitable found


def scan_show(show_name, show_cfg, threshold_gb):
    """Scan rlsbb for a specific show. Returns best result or None.
    Supports multiple search terms via search_terms list in config,
    or a date_search field to auto-add date-specific searches.
    """
    try:
        from scraper import search_rlsbb
        from scheduler import get_best_live_link
        from datetime import date as _date, timedelta

        # Support single search term or list
        raw_search = show_cfg.get("search", show_name)
        search_terms = raw_search if isinstance(raw_search, list) else [raw_search]

        # Auto-add date-specific search if configured (for shows with inconsistent titles)
        if show_cfg.get("date_search"):
            days_back = show_cfg.get("date_search_days_back", 7)
            recent_date = _date.today() - timedelta(days=days_back)
            date_str = recent_date.strftime("%Y.%m.%d")
            date_term = f"{show_cfg['date_search']} {date_str}"
            if date_term not in search_terms:
                search_terms.append(date_term)

        pref_groups = show_cfg.get("pref_groups", [])

        # Merge results from all search terms using wrestling-specific scraper
        all_results = []
        seen_titles = set()
        for term in search_terms:
            for r in search_rlsbb_wrestling(term):
                t = r.get("title", "")
                if t not in seen_titles:
                    seen_titles.add(t)
                    all_results.append(r)

        if not all_results:
            return None

        best = get_best_wrestling_result(all_results, pref_groups, threshold_gb)
        if not best:
            return None

        live_link = get_best_live_link(best.get("links", []))
        if not live_link:
            return None

        size_mb = best.get("file_size_mb", 0)
        size_str = f"{size_mb/1024:.1f}GB" if size_mb > 1024 else f"{int(size_mb)}MB"

        return {
            "title": best.get("title", ""),
            "quality": best.get("quality", "unknown"),
            "size_mb": size_mb,
            "size_str": size_str,
            "link": live_link,
            "host": live_link.get("host", ""),
            "is_ppv": is_ppv(best.get("title", "")),
            "found_at": datetime.now().isoformat(),
            "downloaded": False
        }
    except Exception as e:
        logger.warning(f"Wrestling scan failed for {show_name}: {e}")
        return None


def run_wrestling_scan(show_names=None):
    """
    Scan specified shows (or all enabled shows if None).
    Updates wrestling_scan.json with results.
    """
    cfg = load_wrestling_config()
    scan = load_wrestling_scan()
    threshold = cfg.get("size_threshold_gb", SIZE_THRESHOLD_GB)

    shows_to_scan = show_names or [k for k, v in cfg["shows"].items() if v.get("enabled")]

    for show_name in shows_to_scan:
        show_cfg = cfg["shows"].get(show_name)
        if not show_cfg:
            continue
        logger.info(f"Wrestling: scanning {show_name}")
        show_threshold = show_cfg.get("size_threshold_gb") or threshold
        result = scan_show(show_name, show_cfg, show_threshold)
        if result:
            # Only update if it's a newer release than what we have
            existing = scan.get(show_name, {})
            if not existing or result["title"] != existing.get("title"):
                scan[show_name] = result
                logger.info(f"Wrestling: found {result['title']} ({result['quality']}, {result['size_str']})")
        else:
            logger.info(f"Wrestling: nothing new for {show_name}")

    save_wrestling_scan(scan)


def run_ppv_scan():
    """
    Check PPV list for events past their expected date.
    Scan for any that haven't been downloaded yet.
    """
    cfg = load_wrestling_config()
    scan = load_wrestling_scan()
    threshold = cfg.get("size_threshold_gb", SIZE_THRESHOLD_GB)
    today = date.today()
    changed = False

    for promotion, ppvs in cfg.get("ppvs", {}).items():
        pref_groups = []
        if promotion == "WWE":
            pref_groups = ["KYR", "NiGHTNiNJAS", "XWT"]
        elif promotion == "AEW":
            pref_groups = ["HEEL", "RAAWWW"]

        for ppv in ppvs:
            name = ppv.get("name", "")
            expected = ppv.get("expected_date", "")
            if not name or not expected:
                continue

            # Only scan if past expected date
            try:
                exp_date = date.fromisoformat(expected)
                if today < exp_date:
                    continue  # Not yet
            except:
                continue

            ppv_key = f"PPV_{name}"
            existing = scan.get(ppv_key, {})

            if existing.get("downloaded"):
                continue  # Already done

            logger.info(f"Wrestling PPV: scanning {name}")
            show_cfg = {"search": name, "pref_groups": pref_groups}
            result = scan_show(name, show_cfg, threshold)
            if result:
                result["is_ppv"] = True
                result["promotion"] = promotion
                scan[ppv_key] = result
                logger.info(f"Wrestling PPV: found {result['title']}")
                changed = True

    if changed:
        save_wrestling_scan(scan)


def send_wrestling_to_jd(scan_key):
    """Send a wrestling result to JDownloader."""
    scan = load_wrestling_scan()
    item = scan.get(scan_key)
    if not item:
        return {"success": False, "error": "Item not found"}

    try:
        from jdownloader import send_to_jdownloader
        from scheduler import add_to_history
        link = item["link"]
        url = link.get("url", link) if isinstance(link, dict) else link
        success = send_to_jdownloader(url, package_name=item["title"])
        if success:
            item["downloaded"] = True
            item["downloaded_at"] = datetime.now().isoformat()
            scan[scan_key] = item
            save_wrestling_scan(scan)
            # Add to history
            add_to_history(
                "WRESTLING: " + scan_key.replace("PPV_", ""),
                0, 0,
                item.get("quality", "unknown"),
                item.get("host", ""),
                item.get("title", ""),
                item.get("size_mb", 0),
                source="wrestling",
                release_name=item.get("title", "")
            )
            return {"success": True}
        return {"success": False, "error": "JD send failed"}
    except Exception as e:
        return {"success": False, "error": str(e)}
