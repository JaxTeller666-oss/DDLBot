"""
Trakt.tv integration for DDLBot.
Handles collection tracking (automatic) and watched marking (manual or auto).
"""

import json
import logging
import os
import time

logger = logging.getLogger()
CONFIG_PATH = "config.json"
TRAKT_API = "https://api.trakt.tv"


def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)


def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


def get_headers():
    cfg = load_config()
    return {
        "Content-Type": "application/json",
        "trakt-api-version": "2",
        "trakt-api-key": cfg.get("trakt_client_id", ""),
        "Authorization": f"Bearer {cfg.get('trakt_access_token', '')}"
    }


def is_configured():
    """Check if Trakt credentials are stored."""
    try:
        cfg = load_config()
        return bool(cfg.get("trakt_access_token") and cfg.get("trakt_client_id"))
    except:
        return False


def refresh_token_if_needed():
    """Refresh access token if it's expired or close to expiry."""
    import requests
    try:
        cfg = load_config()
        created_at = cfg.get("trakt_created_at", 0)
        expires_in = cfg.get("trakt_expires_in", 604800)
        # Refresh if less than 1 day remaining
        if time.time() < created_at + expires_in - 86400:
            return True

        logger.info("Trakt: refreshing access token")
        r = requests.post(f"{TRAKT_API}/oauth/token",
            headers={"Content-Type": "application/json"},
            json={
                "refresh_token": cfg.get("trakt_refresh_token"),
                "client_id": cfg.get("trakt_client_id"),
                "client_secret": cfg.get("trakt_client_secret"),
                "redirect_uri": "urn:ietf:wg:oauth:2.0:oob",
                "grant_type": "refresh_token"
            }, timeout=10)

        if r.status_code == 200:
            data = r.json()
            cfg["trakt_access_token"] = data["access_token"]
            cfg["trakt_refresh_token"] = data["refresh_token"]
            cfg["trakt_created_at"] = data["created_at"]
            cfg["trakt_expires_in"] = data["expires_in"]
            save_config(cfg)
            logger.info("Trakt: token refreshed successfully")
            return True
        else:
            logger.warning(f"Trakt: token refresh failed: {r.status_code}")
            return False
    except Exception as e:
        logger.warning(f"Trakt: token refresh error: {e}")
        return False


def get_tmdb_id(show_name):
    """Get TMDB ID — checks show_schedules first, then searches TMDB by name."""
    try:
        with open("data/show_schedules.json") as f:
            schedules = json.load(f)
        cfg = schedules.get(show_name, {})
        stored = cfg.get("tmdb_id_override") or cfg.get("tmdb_id")
        if stored:
            return stored
    except:
        pass

    # Fall back to TMDB search
    try:
        from tmdb import search_show
        result = search_show(show_name)
        if result:
            tmdb_id = result.get("id")
            # Cache it back to show_schedules for future use
            try:
                with open("data/show_schedules.json") as f:
                    schedules = json.load(f)
                if show_name in schedules:
                    schedules[show_name]["tmdb_id"] = tmdb_id
                    with open("data/show_schedules.json", "w") as f:
                        json.dump(schedules, f, indent=2)
            except:
                pass
            return tmdb_id
    except Exception as e:
        logger.warning(f"Trakt: TMDB lookup failed for {show_name}: {e}")
    return None


def mark_collection(show_name, season, episode, tmdb_id=None):
    """
    Add episode to Trakt collection (automatic — called on every download).
    Uses TMDB ID for lookup. Falls back to show name search if no ID.
    """
    import requests
    if not is_configured():
        return False
    refresh_token_if_needed()

    tid = tmdb_id or get_tmdb_id(show_name)
    if not tid:
        logger.debug(f"Trakt collection: no TMDB ID for {show_name}, skipping")
        return False

    try:
        payload = {
            "episodes": [{
                "watched_at": "just_now",
                "ids": {"tmdb": int(tid)},
                "seasons": [{"number": season, "episodes": [{"number": episode}]}]
            }]
        }
        # Trakt collection uses show-level payload
        payload = {
            "shows": [{
                "ids": {"tmdb": int(tid)},
                "seasons": [{
                    "number": season,
                    "episodes": [{"number": episode, "collected_at": "just_now"}]
                }]
            }]
        }
        r = requests.post(f"{TRAKT_API}/sync/collection",
            headers=get_headers(), json=payload, timeout=10)
        if r.status_code in (200, 201):
            logger.info(f"Trakt: added to collection {show_name} S{season:02d}E{episode:02d}")
            return True
        else:
            logger.warning(f"Trakt collection failed: {r.status_code} {r.text[:100]}")
            return False
    except Exception as e:
        logger.warning(f"Trakt collection error: {e}")
        return False


def mark_watched(show_name, season, episode, tmdb_id=None):
    """
    Add episode to Trakt watched history.
    Called manually (user ticks checkbox) or automatically depending on mode.
    """
    import requests
    if not is_configured():
        return False
    refresh_token_if_needed()

    tid = tmdb_id or get_tmdb_id(show_name)
    if not tid:
        logger.debug(f"Trakt watched: no TMDB ID for {show_name}, skipping")
        return False

    try:
        payload = {
            "shows": [{
                "ids": {"tmdb": int(tid)},
                "seasons": [{
                    "number": season,
                    "episodes": [{"number": episode, "watched_at": "just_now"}]
                }]
            }]
        }
        r = requests.post(f"{TRAKT_API}/sync/history",
            headers=get_headers(), json=payload, timeout=10)
        if r.status_code in (200, 201):
            logger.info(f"Trakt: marked watched {show_name} S{season:02d}E{episode:02d}")
            return True
        else:
            logger.warning(f"Trakt watched failed: {r.status_code} {r.text[:100]}")
            return False
    except Exception as e:
        logger.warning(f"Trakt watched error: {e}")
        return False


def get_watched_mode():
    """Return 'manual' or 'auto'."""
    try:
        cfg = load_config()
        return cfg.get("trakt_watched_mode", "manual")
    except:
        return "manual"


def trakt_status():
    """Return connection status for dashboard health indicator."""
    import requests
    if not is_configured():
        return {"connected": False, "username": None}
    try:
        refresh_token_if_needed()
        r = requests.get(f"{TRAKT_API}/users/me",
            headers=get_headers(), timeout=8)
        if r.status_code == 200:
            data = r.json()
            return {"connected": True, "username": data.get("username")}
        return {"connected": False, "username": None}
    except:
        return {"connected": False, "username": None}
