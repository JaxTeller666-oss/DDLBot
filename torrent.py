"""
torrent.py - Torrent search via EZTV (TV) and qBittorrent integration
Self-contained module for One-Off search fallback.
To remove: delete this file and remove torrent references from app.py
"""

import requests
import logging

logger = logging.getLogger()

EZTV_API = "https://eztv.re/api/get-torrents"
QB_URL = "http://localhost:8081"
QB_USER = "YOUR_QB_USERNAME"
QB_PASS = "Aug291997!"
HEADERS = {"User-Agent": "DDLBot/1.0"}

FOREIGN = ["german", "french", "spanish", "italian", "dutch", "russian",
           "turkish", "portuguese", "swedish", "norwegian", "danish",
           "hebrew", "arabic", "hindi", "korean", "japanese", "chinese"]


def get_qb_session():
    """Authenticate with qBittorrent Web UI and return session."""
    try:
        s = requests.Session()
        r = s.post(f"{QB_URL}/api/v2/auth/login",
            data={"username": QB_USER, "password": QB_PASS},
            headers={"Referer": QB_URL},
            timeout=5)
        if r.text == "Ok.":
            return s
        logger.warning(f"qBittorrent login failed: {r.text}")
        return None
    except Exception as e:
        logger.warning(f"qBittorrent connection failed: {e}")
        return None


def search_eztv(query, imdb_id=None, limit=20):
    """
    Search EZTV for TV show torrents.
    Uses IMDB ID if available for accurate results, falls back to title filtering.
    Returns list of results sorted by seeds descending.
    """
    try:
        params = {"limit": limit, "page": 1}
        if imdb_id:
            # Strip 'tt' prefix if present
            numeric_id = str(imdb_id).replace("tt", "")
            params["imdb_id"] = numeric_id
        
        r = requests.get(EZTV_API, params=params, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []

        data = r.json()
        torrents = data.get("torrents", [])

        # Filter by episode code if present in query (e.g. S08E15)
        import re as _re
        ep_match = _re.search(r'[Ss](\d{2})[Ee](\d{2})', query)
        if ep_match:
            ep_code = ep_match.group(0).upper()  # e.g. S08E15
            s_num = ep_match.group(1)
            e_num = ep_match.group(2)
            torrents = [t for t in torrents if
                _re.search('[Ss]0*' + str(int(s_num)) + '[Ee]0*' + str(int(e_num)),
                t.get("filename", ""), _re.IGNORECASE)]
        elif not imdb_id:
            # No episode and no IMDB ID - filter by all query terms
            query_lower = query.lower()
            torrents = [t for t in torrents
                       if all(w in t.get("filename", "").lower() for w in query_lower.split())]

        # Filter foreign releases
        torrents = [t for t in torrents
                   if not any(f in t.get("filename", "").lower() for f in FOREIGN)]

        # Parse and sort
        results = []
        for t in torrents:
            size_bytes = int(t.get("size_bytes", 0) or 0)
            results.append({
                "title": t.get("filename", ""),
                "seeds": int(t.get("seeds", 0) or 0),
                "size_mb": round(size_bytes / (1024 * 1024), 1),
                "size_gb": round(size_bytes / (1024 ** 3), 2),
                "magnet": t.get("magnet_url", ""),
                "source": "EZTV"
            })

        return sorted(results, key=lambda x: x["seeds"], reverse=True)

    except Exception as e:
        logger.warning(f"EZTV search failed for '{query}': {e}")
        return []


def send_to_qbittorrent(magnet, save_path="/Users/YOUR_USERNAME/Downloads", name=""):
    """Send a magnet link to qBittorrent."""
    try:
        s = get_qb_session()
        if not s:
            return {"success": False, "error": "Could not connect to qBittorrent"}

        data = {
            "urls": magnet,
            "savepath": save_path,
        }
        if name:
            data["rename"] = name

        r = s.post(f"{QB_URL}/api/v2/torrents/add", data=data,
                   headers={"Referer": QB_URL}, timeout=10)

        if r.status_code == 200 and r.text == "Ok.":
            logger.info(f"Sent to qBittorrent: {name or magnet[:60]}")
            return {"success": True}
        else:
            return {"success": False, "error": f"qBittorrent error: {r.text}"}

    except Exception as e:
        logger.warning(f"qBittorrent send failed: {e}")
        return {"success": False, "error": str(e)}


def qb_status():
    """Check if qBittorrent is reachable."""
    try:
        s = get_qb_session()
        return s is not None
    except:
        return False


def cleanup_completed_torrents(added_within_minutes=30):
    """
    Check qBittorrent for completed torrents added within the last X minutes
    and remove them from the queue (keeping the downloaded files).
    Only touches recently added torrents to avoid disturbing existing downloads.
    """
    try:
        import time
        s = get_qb_session()
        if not s:
            return

        r = s.get(f"{QB_URL}/api/v2/torrents/info",
            params={"filter": "completed"},
            headers={"Referer": QB_URL}, timeout=10)

        if r.status_code != 200:
            return

        torrents = r.json()
        if not torrents:
            return

        now = time.time()
        cutoff = now - (added_within_minutes * 60)

        for t in torrents:
            hash_val = t.get("hash", "")
            name = t.get("name", "")
            added_on = t.get("added_on", 0)  # Unix timestamp

            # Only remove torrents added within the window
            if not hash_val or added_on < cutoff:
                if added_on < cutoff:
                    logger.debug(f"Torrent cleanup: skipping '{name}' (added too long ago)")
                continue

            # Remove torrent but keep files
            s.post(f"{QB_URL}/api/v2/torrents/delete",
                data={"hashes": hash_val, "deleteFiles": "false"},
                headers={"Referer": QB_URL}, timeout=10)
            logger.info(f"Torrent cleanup: removed '{name}' from qB queue (files kept)")

    except Exception as e:
        logger.warning(f"qBittorrent cleanup failed: {e}")
