"""
RBB Tracker - Self-contained module for tracking specific RBB releases.
Runs independently of main DDLBot queue logic.
To remove: delete this file and remove rbb_tracker references from scheduler.py and app.py.

Shows tracked:
- Last Week Tonight with John Oliver -> /Volumes/UserHD/TV/Last Week Tonight/S{season}
- Survivor -> /Volumes/UserHD/TV/Survivor/S{season}
"""

import json
import os
import shutil
import logging
import requests
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

TRACKER_CONFIG_PATH = "data/rbb_config.json"

DEFAULT_SHOWS = {
    "Last Week Tonight with John Oliver": {
        "search_term": "Last Week Tonight",
        "dest_base": "/Volumes/YOUR_DRIVE/TV/Last Week Tonight",
        "group": "RBB",
        "match_string": "",
    },
    "Survivor": {
        "search_term": "Survivor",
        "dest_base": "/Volumes/YOUR_DRIVE/TV/Survivor",
        "group": "RBB",
        "match_string": "",
    },
    "The Rookie": {
        "search_term": "The Rookie",
        "dest_base": "/Volumes/YOUR_DRIVE/TV/The.Rookie",
        "group": "MeGusta",
        "match_string": "HEVC",
    }
}

def load_rbb_shows():
    """Load tracked shows from config file, falling back to defaults."""
    try:
        with open(TRACKER_CONFIG_PATH) as f:
            return json.load(f)
    except:
        # First run - save defaults
        save_rbb_shows(DEFAULT_SHOWS)
        return DEFAULT_SHOWS

def save_rbb_shows(shows):
    with open(TRACKER_CONFIG_PATH, "w") as f:
        json.dump(shows, f, indent=2)

# For backwards compatibility
RBB_SHOWS = load_rbb_shows()

RBB_STATE_PATH = "data/rbb_tracker.json"
RLSBB_SEARCH_URL = "https://rlsbb.ru"
HEADERS = {"User-Agent": "Mozilla/5.0"}
SEARCH_INTERVAL_MINUTES = 30
GIVE_UP_HOURS = 24


def load_rbb_state():
    try:
        with open(RBB_STATE_PATH) as f:
            return json.load(f)
    except:
        return {}


def save_rbb_state(state):
    with open(RBB_STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def get_dest_folder(show_name, season):
    """Build destination folder path dynamically from season number."""
    cfg = load_rbb_shows().get(show_name)
    if not cfg:
        return None
    return os.path.join(cfg["dest_base"], f"S{season:02d}")


def search_rlsbb_for_rbb(show_name, season, episode):
    """
    Search rlsbb for the RBB/P2P release of a specific episode.
    Uses direct HTML parsing to find releases that may have no quality tag (P2P).
    """
    try:
        import requests as _req
        from bs4 import BeautifulSoup
        cfg = load_rbb_shows().get(show_name, {})
        search_term = f"{cfg.get('search_term', show_name)} S{season:02d}E{episode:02d}"
        group = cfg.get("group", "RBB").upper()
        match_string = cfg.get("match_string", "").upper()
        match_quality = cfg.get("match_quality", "").upper()  # e.g. "1080p" — if set, title must contain it
        ep_code = f"S{season:02d}E{episode:02d}".upper()

        headers = {"User-Agent": "Mozilla/5.0"}
        url = f"https://rlsbb.ru/?s={search_term.replace(' ', '+')}"
        r = _req.get(url, headers=headers, timeout=15)
        if r.status_code != 200:
            return None

        soup = BeautifulSoup(r.text, "html.parser")

        # Search all bold/strong text on the page for group match
        for elem in soup.find_all(["strong", "b", "p"]):
            text = elem.get_text(strip=True)
            text_upper = text.upper()
            if group not in text_upper:
                continue
            if ep_code not in text_upper:
                continue
            if match_string and match_string not in text_upper:
                continue
            if match_quality and match_quality not in text_upper:
                continue

            # Found matching release — extract links from surrounding elements
            links = []
            # Check this element and siblings for rapidgator links
            for a in elem.find_all("a", href=True):
                href = a.get("href", "")
                if "rapidgator" in href.lower():
                    links.append({"host": "rapidgator", "url": href})
                elif "nitroflare" in href.lower():
                    links.append({"host": "nitroflare", "url": href})

            # Also check next siblings
            nxt = elem.find_next_sibling()
            steps = 0
            while nxt and steps < 10:
                for a in nxt.find_all("a", href=True):
                    href = a.get("href", "")
                    if "rapidgator" in href.lower():
                        links.append({"host": "rapidgator", "url": href})
                    elif "nitroflare" in href.lower():
                        links.append({"host": "nitroflare", "url": href})
                nxt = nxt.find_next_sibling()
                steps += 1

            if not links:
                continue

            # Prefer rapidgator
            best_link = next((l for l in links if l["host"] == "rapidgator"), links[0])

            # Get clean title from original case text
            import re as _re
            title_match = _re.search(r'([\w\.\-]+S\d{2}E\d{2}[\w\.\-]+)', text, _re.IGNORECASE)
            title_line = title_match.group(1) if title_match else text[:80].strip()

            return {
                "title": title_line,
                "link": best_link,
                "quality": "unknown"
            }

        return None
    except Exception as e:
        logger.warning(f"RBB search failed for {show_name} S{season:02d}E{episode:02d}: {e}")
        return None


def send_to_jdownloader(title, link):
    """Send link to JDownloader."""
    try:
        from jdownloader import get_jd_device
        device = get_jd_device(retries=2)
        if not device:
            return False
        # link can be a dict {'host':..., 'url':...} or a plain URL string
        url = link.get('url', link) if isinstance(link, dict) else link
        device.linkgrabber.add_links([{
            "autostart": True,
            "links": url,
            "packageName": title,
            "destinationFolder": "/Users/YOUR_USERNAME/Downloads",
            "comment": "RBB Tracker"
        }])
        return True
    except Exception as e:
        logger.warning(f"RBB JD send failed: {e}")
        return False


def is_userhd_mounted():
    """Check if UserHD is mounted and accessible."""
    return os.path.exists("/Volumes/YOUR_DRIVE")


def move_completed_rbb_downloads():
    """
    Check Downloads folder for completed RBB files and move them
    to the correct season folder on UserHD.
    """
    if not is_userhd_mounted():
        logger.warning("RBB Tracker: UserHD not mounted - skipping file move")
        return

    state = load_rbb_state()
    downloads_dir = "/Users/YOUR_USERNAME/Downloads"
    changed = False

    for key, item in list(state.items()):
        if item.get("status") != "sent":
            continue
        if item.get("moved"):
            continue

        show_name = item.get("show_name")
        season = item.get("season")
        episode = item.get("episode")
        expected_title = item.get("release_title", "")

        if not expected_title:
            continue

        # Look for matching file in Downloads — case insensitive
        cfg = load_rbb_shows().get(show_name, {})
        group = cfg.get("group", "RBB").upper()
        ep_code = f"S{season:02d}E{episode:02d}".upper()
        for fname in os.listdir(downloads_dir):
            fname_upper = fname.upper()
            if ep_code in fname_upper and (group in fname_upper or "RBB" in fname_upper or "MEGUSTA" in fname_upper):
                src = os.path.join(downloads_dir, fname)
                if not os.path.isfile(src):
                    continue

                dest_folder = get_dest_folder(show_name, season)
                if not dest_folder:
                    continue

                # Create destination folder if needed
                os.makedirs(dest_folder, exist_ok=True)
                dest = os.path.join(dest_folder, fname)

                try:
                    # Record source size before move for integrity check
                    src_size = os.path.getsize(src)
                    shutil.move(src, dest)
                    # Verify integrity after move
                    ok, s_size, d_size = verify_file_integrity(None, dest)
                    if not ok or (d_size and src_size and d_size < src_size * 0.99):
                        logger.warning(f"RBB Tracker: file integrity check FAILED for {fname} (src={src_size}, dest={d_size})")
                        try:
                            from notifications import notify_pushover
                            notify_pushover(
                                "DDLBot - File Integrity Warning",
                                f"{fname} may be truncated after move to UserHD ({d_size}/{src_size} bytes)"
                            )
                        except:
                            pass
                    state[key]["moved"] = True
                    state[key]["moved_at"] = datetime.now().isoformat()
                    state[key]["dest"] = dest
                    state[key]["file_size_bytes"] = d_size
                    changed = True
                    logger.info(f"RBB Tracker: moved {fname} -> {dest} ({d_size} bytes)")
                    try:
                        from notifications import notify_pushover
                        size_str = f"{round(d_size/1024/1024, 1)}MB" if d_size else "?"
                        notify_pushover(
                            "DDLBot - RBB Ready",
                            f"{show_name} S{season:02d}E{episode:02d} moved to UserHD ({size_str})"
                        )
                    except:
                        pass
                except Exception as e:
                    logger.warning(f"RBB move failed for {fname}: {e}")

    if changed:
        save_rbb_state(state)


def trigger_rbb_search(show_name, season, episode):
    """
    Called when xREL detects any release for a tracked show.
    Adds item to RBB state for tracking.
    """
    if show_name not in load_rbb_shows():
        return

    key = f"{show_name}_S{season:02d}E{episode:02d}"
    state = load_rbb_state()

    if key in state:
        return  # Already tracking

    state[key] = {
        "show_name": show_name,
        "season": season,
        "episode": episode,
        "status": "searching",
        "triggered_at": datetime.now().isoformat(),
        "give_up_at": (datetime.now() + timedelta(hours=GIVE_UP_HOURS)).isoformat(),
        "last_checked": None,
        "release_title": None,
        "moved": False
    }
    save_rbb_state(state)
    logger.info(f"RBB Tracker: started tracking {key}")


def process_rbb_queue():
    """
    Main loop - called every 30 minutes by scheduler.
    Searches for RBB releases of tracked episodes.
    """
    state = load_rbb_state()
    changed = False
    now = datetime.now()

    for key, item in list(state.items()):
        if item.get("status") not in ("searching",):
            continue

        show_name = item["show_name"]
        season = item["season"]
        episode = item["episode"]

        # Check give_up time
        give_up = datetime.fromisoformat(item["give_up_at"])
        if now > give_up:
            state[key]["status"] = "not_found"
            changed = True
            logger.info(f"RBB Tracker: giving up on {key} after 24h")
            try:
                from notifications import notify_pushover
                notify_pushover(
                    "DDLBot - Saved Version Missing",
                    f"{show_name} S{season:02d}E{episode:02d} - no matching release found after 24h"
                )
            except:
                pass
            continue

        # Check interval
        last = item.get("last_checked")
        if last:
            mins_since = (now - datetime.fromisoformat(last)).total_seconds() / 60
            if mins_since < SEARCH_INTERVAL_MINUTES:
                continue

        # Search rlsbb
        state[key]["last_checked"] = now.isoformat()
        changed = True
        logger.info(f"RBB Tracker: searching for {key}")
        result = search_rlsbb_for_rbb(show_name, season, episode)

        if result:
            logger.info(f"RBB Tracker: found {result['title']}")
            state[key]["status"] = "found"
            state[key]["release_title"] = result["title"]
            state[key]["link"] = result["link"]

            # Send to JDownloader
            if send_to_jdownloader(result["title"], result["link"]):
                state[key]["status"] = "sent"
                state[key]["sent_at"] = now.isoformat()
                logger.info(f"RBB Tracker: sent to JD - {result['title']}")
                # Add to history as saved_version
                try:
                    import json as _json
                    from datetime import datetime as _dt
                    _hist_path = "data/history.json"
                    try:
                        with open(_hist_path) as _hf:
                            _hist = _json.load(_hf)
                    except Exception:
                        _hist = {}
                    _link = result["link"]
                    _host = _link.get("host", "unknown") if isinstance(_link, dict) else "unknown"
                    _hkey = f"{show_name}_S{season:02d}E{episode:02d}"
                    _hist[_hkey] = {
                        "show_name": show_name,
                        "season": season,
                        "episode": episode,
                        "quality": result.get("quality", "unknown"),
                        "host": _host,
                        "search_term": result["title"],
                        "release_name": result["title"],
                        "file_size_mb": result.get("file_size_mb", 0),
                        "downloaded_at": _dt.now().isoformat(),
                        "source": "saved_version",
                        "trakt_watched": False
                    }
                    with open(_hist_path, "w") as _hf:
                        _json.dump(_hist, _hf, indent=2)
                    logger.info(f"RBB Tracker: history written for {_hkey}")
                except Exception as he:
                    logger.warning(f"RBB history write failed: {he}")
                try:
                    from notifications import notify_pushover
                    notify_pushover(
                        "DDLBot - RBB Found!",
                        f"{result['title']} sent to JDownloader"
                    )
                except:
                    pass

    if changed:
        # Reload fresh before saving to avoid overwriting concurrent changes
        fresh = load_rbb_state()
        for k, v in state.items():
            fresh[k] = v
        save_rbb_state(fresh)

    # Also check for completed downloads to move
    move_completed_rbb_downloads()

    # Auto-clear: moved entries after 15 min, not_found entries after 1 hour
    state = load_rbb_state()
    cleared = []
    for key, item in list(state.items()):
        show_name = item.get("show_name", key)
        season = item.get("season", 0)
        episode = item.get("episode", 0)
        if item.get("moved"):
            moved_at = item.get("moved_at")
            if moved_at and (now - datetime.fromisoformat(moved_at)).total_seconds() > 900:  # 15 min
                cleared.append(key)
        elif item.get("status") == "not_found":
            give_up = item.get("give_up_at")
            if give_up and (now - datetime.fromisoformat(give_up)).total_seconds() > 3600:  # 1 hour after give_up
                cleared.append(key)
                try:
                    from notifications import notify_pushover
                    notify_pushover(
                        "DDLBot - Saved Version Not Found",
                        f"{show_name} S{season:02d}E{episode:02d} - no RBB release found after 24h"
                    )
                except:
                    pass
    if cleared:
        for key in cleared:
            del state[key]
            logger.info(f"RBB Tracker: auto-cleared {key}")
        save_rbb_state(state)


def verify_file_integrity(src, dest):
    """
    Verify moved file size matches source.
    Returns (ok, src_size, dest_size)
    """
    try:
        src_size = os.path.getsize(src) if os.path.exists(src) else None
        dest_size = os.path.getsize(dest) if os.path.exists(dest) else None
        if src_size and dest_size:
            # Allow 1% tolerance for filesystem metadata differences
            ok = abs(src_size - dest_size) / src_size < 0.01
            return ok, src_size, dest_size
        return dest_size is not None and dest_size > 0, src_size, dest_size
    except Exception as e:
        logger.warning(f"File integrity check failed: {e}")
        return True, None, None  # Assume OK if check fails


def manual_rbb_search(show_name, season, episode):
    """
    Manually trigger an immediate RBB search for a specific episode.
    Bypasses the 30min interval check.
    """
    shows = load_rbb_shows()
    if show_name not in shows:
        return {"success": False, "error": f"{show_name} not in RBB tracker"}

    key = f"{show_name}_S{season:02d}E{episode:02d}"
    state = load_rbb_state()

    if key not in state:
        state[key] = {
            "show_name": show_name,
            "season": season,
            "episode": episode,
            "status": "searching",
            "triggered_at": datetime.now().isoformat(),
            "give_up_at": (datetime.now() + timedelta(hours=GIVE_UP_HOURS)).isoformat(),
            "last_checked": None,
            "release_title": None,
            "moved": False
        }
        save_rbb_state(state)

    result = search_rlsbb_for_rbb(show_name, season, episode)
    if result:
        state = load_rbb_state()
        state[key]["status"] = "found"
        state[key]["release_title"] = result["title"]
        state[key]["link"] = result["link"]
        state[key]["last_checked"] = datetime.now().isoformat()
        if send_to_jdownloader(result["title"], result["link"]):
            state[key]["status"] = "sent"
            state[key]["sent_at"] = datetime.now().isoformat()
        save_rbb_state(state)
        return {"success": True, "found": True, "title": result["title"]}
    else:
        state = load_rbb_state()
        if key in state:
            state[key]["last_checked"] = datetime.now().isoformat()
            save_rbb_state(state)
        return {"success": True, "found": False}

