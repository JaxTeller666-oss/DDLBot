import requests
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

XREL_API = "https://api.xrel.to/v2/search/releases.json"
HEADERS = {"User-Agent": "DDLBot/1.0"}

def search_xrel(show_name, season, episode, timeout=10):
    """
    Search xREL for a specific TV episode.
    Returns list of matching releases sorted by quality preference.
    Each result has: dirname, group_name, size_mb, quality, is_english, time
    """
    query = f"{show_name.replace(' ', '.')} S{season:02d}E{episode:02d}"
    try:
        r = requests.get(XREL_API,
            params={"q": query, "scene": 1},
            headers=HEADERS, timeout=timeout)
        if r.status_code != 200:
            logger.warning(f"xREL returned {r.status_code} for {query}")
            return []

        data = r.json()
        results = data.get("results", [])
        if not results:
            return []

        parsed = []
        for rel in results:
            dirname = rel.get("dirname", "")
            group = rel.get("group_name", "")
            size_num = rel.get("size", {}).get("number", 0)
            size_unit = rel.get("size", {}).get("unit", "MB")
            size_mb = size_num if size_unit == "MB" else size_num * 1024
            is_english = rel.get("flags", {}).get("english", False)
            pre_time = rel.get("time", 0)

            # Detect quality from dirname
            dn = dirname.lower()
            if "2160p" in dn or "4k" in dn:
                quality = "2160p"
            elif "1080p" in dn:
                quality = "1080p"
            elif "720p" in dn:
                quality = "720p"
            else:
                quality = "unknown"

            # Verify season/episode match
            s_match = rel.get("tv_season") == season
            e_match = rel.get("tv_episode") == episode
            if not (s_match and e_match):
                continue

            parsed.append({
                "dirname": dirname,
                "group_name": group,
                "size_mb": round(size_mb, 1),
                "quality": quality,
                "is_english": is_english,
                "pre_time": pre_time,
                "pre_time_str": datetime.fromtimestamp(pre_time).strftime("%H:%M") if pre_time else ""
            })

        logger.info(f"xREL: {len(parsed)} release(s) found for {query}")
        return parsed

    except Exception as e:
        logger.warning(f"xREL search failed for {query}: {e}")
        return []


def get_best_xrel_release(show_name, season, episode, quality_order=None, blacklist=None):
    """
    Get the best available release from xREL for a TV episode.
    Filters out blacklisted groups and non-English releases.
    Returns the best match or None.
    """
    if quality_order is None:
        quality_order = ["2160p", "1080p", "720p", "unknown"]
    if blacklist is None:
        blacklist = []

    results = search_xrel(show_name, season, episode)
    if not results:
        return None

    # Filter out blacklisted groups and non-English
    filtered = [r for r in results
                if r["group_name"].lower() not in [b.lower() for b in blacklist]
                and r["is_english"]]

    if not filtered:
        # Fall back to all results if filtering removes everything
        filtered = [r for r in results
                    if r["group_name"].lower() not in [b.lower() for b in blacklist]]

    if not filtered:
        return None

    # Sort by quality preference
    def quality_rank(r):
        q = r["quality"]
        return quality_order.index(q) if q in quality_order else 99

    filtered.sort(key=quality_rank)
    return filtered[0]


def episode_released_on_xrel(show_name, season, episode):
    """
    Quick check: has this episode been released on xREL at all?
    Returns True/False.
    """
    results = search_xrel(show_name, season, episode)
    return len(results) > 0


def get_show_xrel_profile(show_name, episodes=3):
    """
    Scan xREL for last N episodes of a show and build a release profile.
    Returns dict with groups, qualities, and typical release times.
    """
    try:
        results = []
        try:
            r = requests.get(XREL_API,
                params={"q": show_name, "scene": 1},
                headers=HEADERS, timeout=10)
            if r.status_code != 200 or not r.text.strip():
                logger.warning(f"xREL unavailable for {show_name} (status {r.status_code}), skipping profile scan")
                return None
        except requests.exceptions.RequestException as e:
            logger.warning(f"xREL unreachable for {show_name}: {e} — falling back to existing air_hour")
            return None

        data = r.json()
        releases = data.get("results", [])

        FOREIGN = ["german", "french", "spanish", "italian", "dutch", "russian",
                   "turkish", "portuguese", "swedish", "norwegian", "danish"]

        # Group by episode, filter foreign
        ep_releases = {}
        for rel in releases:
            dirname = rel.get("dirname", "")
            dn = dirname.lower()
            if any(x in dn for x in FOREIGN):
                continue
            season = rel.get("tv_season")
            ep = rel.get("tv_episode")
            if not season or not ep:
                continue
            ep_key = f"S{season:02d}E{ep:02d}"
            if ep_key not in ep_releases:
                ep_releases[ep_key] = []
            dn_lower = dirname.lower()
            quality = "2160p" if "2160p" in dn_lower else "1080p" if "1080p" in dn_lower else "720p" if "720p" in dn_lower else "unknown"
            pre_time = rel.get("time", 0)
            ep_releases[ep_key].append({
                "group": rel.get("group_name", ""),
                "quality": quality,
                "timestamp": pre_time,
                "dirname": dirname,
                "size_mb": rel.get("size", {}).get("number", 0)
            })

        # Keep only last N unique episodes
        sorted_eps = sorted(ep_releases.keys(), reverse=True)[:episodes]

        # Build profile
        all_groups = {}
        release_hours = []
        qualities_found = set()

        for ep_key in sorted_eps:
            rels = ep_releases[ep_key]
            sorted_rels = sorted(rels, key=lambda x: x["timestamp"])
            # Collect all qualities and groups
            for rel in sorted_rels:
                if rel["quality"] in ("1080p", "2160p"):
                    qualities_found.add(rel["quality"])
                    group = rel["group"]
                    if group not in all_groups:
                        all_groups[group] = {"count": 0, "qualities": set()}
                    all_groups[group]["count"] += 1
                    all_groups[group]["qualities"].add(rel["quality"])
            # For release hour: prefer earliest 2160p, fallback to earliest 1080p
            from datetime import datetime
            best_rel = None
            for rel in sorted_rels:
                if rel["quality"] == "2160p":
                    best_rel = rel
                    break
            if not best_rel:
                for rel in sorted_rels:
                    if rel["quality"] == "1080p":
                        best_rel = rel
                        break
            if best_rel:
                dt = datetime.fromtimestamp(best_rel["timestamp"])
                release_hours.append(dt.hour)

        # Calculate typical release hour (local time) - use median to reduce outlier skew
        if release_hours:
            sorted_hours = sorted(release_hours)
            mid = len(sorted_hours) // 2
            if len(sorted_hours) % 2 == 0:
                avg_hour = round((sorted_hours[mid-1] + sorted_hours[mid]) / 2)
            else:
                avg_hour = sorted_hours[mid]
        else:
            avg_hour = None

        # Convert groups sets to lists for JSON serialization
        groups_clean = {g: {"count": v["count"], "qualities": list(v["qualities"])}
                       for g, v in all_groups.items()}

        # Calculate typical day offset vs TMDB air date
        day_offsets = []
        try:
            from tmdb import get_tmdb_params
            import requests as _req, re as _re
            p = get_tmdb_params()
            sr = _req.get("https://api.themoviedb.org/3/search/tv",
                params={"api_key": p["api_key"], "query": show_name}, timeout=8)
            tmdb_results = sr.json().get("results", [])
            if tmdb_results:
                show_id = tmdb_results[0]["id"]
                for ep_key in sorted_eps:
                    m = _re.match(r"S(\d+)E(\d+)", ep_key)
                    if not m: continue
                    s_num, e_num = int(m.group(1)), int(m.group(2))
                    ep_r = _req.get(f"https://api.themoviedb.org/3/tv/{show_id}/season/{s_num}/episode/{e_num}",
                        params={"api_key": p["api_key"]}, timeout=8)
                    air_date_str = ep_r.json().get("air_date", "")
                    if not air_date_str: continue
                    rels = ep_releases.get(ep_key, [])
                    if not rels: continue
                    earliest = min(rels, key=lambda x: x["timestamp"])
                    pre_date = datetime.fromtimestamp(earliest["timestamp"]).date()
                    tmdb_date = datetime.strptime(air_date_str, "%Y-%m-%d").date()
                    offset = (pre_date - tmdb_date).days
                    if -1 <= offset <= 2:
                        day_offsets.append(offset)
        except Exception as _e:
            pass

        avg_day_offset = None
        if day_offsets:
            sorted_offsets = sorted(day_offsets)
            avg_day_offset = sorted_offsets[len(sorted_offsets)//2]

        return {
            "show": show_name,
            "episodes_scanned": sorted_eps,
            "typical_release_hour": avg_hour,
            "typical_day_offset": avg_day_offset,
            "groups": groups_clean,
            "qualities": list(qualities_found)
        }

    except Exception as e:
        logger.warning(f"xREL profile scan failed for {show_name}: {e}")
        return None
