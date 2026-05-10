import requests
import json
import logging
from datetime import date, datetime, timedelta

logger = logging.getLogger(__name__)
CONFIG_PATH = "config.json"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)

def get_tmdb_params():
    config = load_config()
    return {
        "api_key": config.get("tmdb_api_key", ""),
        "session_id": config.get("tmdb_session_id", ""),
        "account_id": config.get("tmdb_account_id", "")
    }

def search_show(show_name):
    """Search TMDB for a TV show. Returns first result or None."""
    p = get_tmdb_params()
    try:
        r = requests.get("https://api.themoviedb.org/3/search/tv",
            params={"api_key": p["api_key"], "query": show_name}, timeout=10)
        results = r.json().get("results", [])
        return results[0] if results else None
    except Exception as e:
        logger.error(f"TMDB search failed for '{show_name}': {e}")
        return None

def get_watchlist():
    """Get all TV shows from TMDB watchlist."""
    p = get_tmdb_params()
    shows = []
    page = 1
    try:
        while True:
            r = requests.get(
                f"https://api.themoviedb.org/3/account/{p['account_id']}/watchlist/tv",
                params={"api_key": p["api_key"], "session_id": p["session_id"],
                        "page": page, "sort_by": "created_at.desc"}, timeout=10)
            data = r.json()
            results = data.get("results", [])
            shows.extend(results)
            if page >= data.get("total_pages", 1):
                break
            page += 1
        logger.info(f"TMDB watchlist: {len(shows)} shows")
        return shows
    except Exception as e:
        logger.error(f"Failed to fetch TMDB watchlist: {e}")
        return []

def add_to_watchlist(show_name):
    """Add a show to TMDB watchlist by name. Returns True if successful."""
    p = get_tmdb_params()
    show = search_show(show_name)
    if not show:
        logger.warning(f"Could not find '{show_name}' on TMDB")
        return False
    try:
        r = requests.post(
            f"https://api.themoviedb.org/3/account/{p['account_id']}/watchlist",
            params={"api_key": p["api_key"], "session_id": p["session_id"]},
            json={"media_type": "tv", "media_id": show["id"], "watchlist": True},
            timeout=10)
        success = r.json().get("success", False)
        if success:
            logger.info(f"Added '{show_name}' (ID:{show['id']}) to TMDB watchlist")
        return success
    except Exception as e:
        logger.error(f"Failed to add '{show_name}' to TMDB watchlist: {e}")
        return False

def remove_from_watchlist(show_name):
    """Remove a show from TMDB watchlist by name."""
    p = get_tmdb_params()
    show = search_show(show_name)
    if not show:
        return False
    try:
        r = requests.post(
            f"https://api.themoviedb.org/3/account/{p['account_id']}/watchlist",
            params={"api_key": p["api_key"], "session_id": p["session_id"]},
            json={"media_type": "tv", "media_id": show["id"], "watchlist": False},
            timeout=10)
        return r.json().get("success", False)
    except Exception as e:
        logger.error(f"Failed to remove '{show_name}' from TMDB watchlist: {e}")
        return False

def mark_episode_watched_tmdb(show_name, season, episode):
    """Mark an episode as watched on TMDB."""
    p = get_tmdb_params()
    show = search_show(show_name)
    if not show:
        logger.warning(f"Could not find '{show_name}' on TMDB for marking watched")
        return False
    try:
        # TMDB uses episode groups - mark via rated episodes
        r = requests.post(
            f"https://api.themoviedb.org/3/tv/{show['id']}/season/{season}/episode/{episode}/rating",
            params={"api_key": p["api_key"], "session_id": p["session_id"]},
            json={"value": 8.0},  # Rate it to mark as watched
            timeout=10)
        success = r.json().get("success", False)
        if success:
            logger.info(f"Marked watched on TMDB: {show_name} S{season:02d}E{episode:02d}")
        return success
    except Exception as e:
        logger.warning(f"TMDB mark watched failed: {e}")
        return False

def get_show_episodes_for_date(show_id, show_name, target_date):
    """Get episodes of a show airing on a specific date from TMDB."""
    p = get_tmdb_params()
    try:
        # Get show details to find current season
        r = requests.get(f"https://api.themoviedb.org/3/tv/{show_id}",
            params={"api_key": p["api_key"]}, timeout=10)
        show_data = r.json()
        seasons = show_data.get("seasons", [])
        target_str = str(target_date)
        episodes = []

        for season in seasons:
            season_num = season.get("season_number", 0)
            if season_num == 0:
                continue
            # Check season air date range
            season_air = season.get("air_date", "")
            if season_air and season_air > target_str:
                continue

            # Get season episodes
            r2 = requests.get(
                f"https://api.themoviedb.org/3/tv/{show_id}/season/{season_num}",
                params={"api_key": p["api_key"]}, timeout=10)
            season_data = r2.json()
            for ep in season_data.get("episodes", []):
                if ep.get("air_date") == target_str:
                    episodes.append({
                        "name": show_name,
                        "season": season_num,
                        "episode": ep["episode_number"],
                        "air_date": target_str,
                        "search_term": f"{show_name} S{season_num:02d}E{ep['episode_number']:02d}",
                        "tmdb_id": show_id
                    })
        return episodes
    except Exception as e:
        logger.warning(f"Could not get episodes for {show_name}: {e}")
        return []

def get_shows_for_date(target_date):
    """Get all watchlisted shows with episodes airing on target_date."""
    import time
    p = get_tmdb_params()
    watchlist = get_watchlist()
    target_str = str(target_date)
    all_episodes = []

    for show in watchlist:
        show_id = show["id"]
        show_name = show.get("name", show.get("original_name", "Unknown"))
        try:
            r = requests.get(f"https://api.themoviedb.org/3/tv/{show_id}",
                params={"api_key": p["api_key"]}, timeout=10)
            data = r.json()

            # Check next_episode_to_air first (fastest)
            next_ep = data.get("next_episode_to_air")
            if next_ep and next_ep.get("air_date") == target_str:
                all_episodes.append({
                    "name": show_name,
                    "season": next_ep["season_number"],
                    "episode": next_ep["episode_number"],
                    "air_date": target_str,
                    "search_term": f"{show_name} S{next_ep['season_number']:02d}E{next_ep['episode_number']:02d}",
                    "tmdb_id": show_id
                })
                continue

            # Also check last_episode_to_air (catches same-day as today)
            last_ep = data.get("last_episode_to_air")
            if last_ep and last_ep.get("air_date") == target_str:
                all_episodes.append({
                    "name": show_name,
                    "season": last_ep["season_number"],
                    "episode": last_ep["episode_number"],
                    "air_date": target_str,
                    "search_term": f"{show_name} S{last_ep['season_number']:02d}E{last_ep['episode_number']:02d}",
                    "tmdb_id": show_id
                })

        except Exception as e:
            logger.warning(f"Could not check {show_name}: {e}")

    logger.info(f"TMDB: {len(all_episodes)} episode(s) airing on {target_date}")
    return all_episodes

def sync_pogdesign_to_tmdb(pogdesign_shows):
    """Add all pogdesign followed shows to TMDB watchlist."""
    added = []
    for show in pogdesign_shows:
        name = show.get("name", "")
        if not name:
            continue
        if add_to_watchlist(name):
            added.append(name)
    logger.info(f"Synced {len(added)} shows from pogdesign to TMDB")
    return added

def sync_tmdb_to_pogdesign(session):
    """Add all TMDB watchlist shows to pogdesign followed list."""
    # This requires pogdesign session and adds shows via their select endpoint
    try:
        import requests as req
        watchlist = get_watchlist()
        added = []
        for show in watchlist:
            name = show.get("name", "")
            if not name:
                continue
            # Search pogdesign for the show slug
            import re
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            r = session.post("https://www.pogdesign.co.uk/cat/show-select/select",
                data={"show": slug},
                headers={"X-Requested-With": "XMLHttpRequest"}, timeout=10)
            if r.status_code == 200:
                added.append(name)
        logger.info(f"Synced {len(added)} shows from TMDB to pogdesign")
        return added
    except Exception as e:
        logger.warning(f"TMDB to pogdesign sync failed: {e}")
        return []

def get_upcoming_episodes(days_ahead=7):
    """Get all upcoming episodes for watchlisted shows in the next N days."""
    watchlist = get_watchlist()
    upcoming = []
    today = date.today()
    for show in watchlist:
        show_id = show["id"]
        show_name = show.get("name", show.get("original_name", "Unknown"))
        for offset in range(days_ahead):
            d = today + timedelta(days=offset)
            episodes = get_show_episodes_for_date(show_id, show_name, d)
            upcoming.extend(episodes)
    return upcoming
