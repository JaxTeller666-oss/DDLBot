import json
import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import threading
import os
import signal
import atexit

logger = logging.getLogger()  # Use root logger to avoid duplicate log entries

def search_rlsbb_with_rss(search_term, quality_order=None, host_priority=None, return_all=False):
    """RSS + scraper combined. Always runs both and merges results."""
    import re
    from scraper import search_rlsbb
    has_episode = bool(re.search(r'[Ss]\d{2}[Ee]\d{2}', search_term))

    scraper_results = search_rlsbb(search_term, quality_order=quality_order,
                                   host_priority=host_priority, return_all=return_all)

    if not has_episode or return_all:
        return scraper_results

    rss_results = []
    try:
        from rss_scraper import poll_rss_for_show
        rss_results = poll_rss_for_show(search_term)
        if rss_results:
            logger.info(f"RSS hit for '{search_term}': {len(rss_results)} result(s)")
        else:
            logger.info(f"RSS miss for '{search_term}'")
    except Exception as e:
        logger.warning(f"RSS error for '{search_term}': {e}")

    if not rss_results:
        return scraper_results

    seen_titles = set()
    merged = []
    for r in scraper_results + rss_results:
        title = r.get("title", "")
        if title not in seen_titles:
            seen_titles.add(title)
            merged.append(r)

    config = load_config()
    qorder = quality_order or config["quality_priority"]["order"]
    merged.sort(key=lambda v: (
        qorder.index(v["quality"]) if v["quality"] in qorder else 99,
        -v.get("file_size_mb", 0)
    ))
    logger.info(f"Merged {len(scraper_results)} scraper + {len(rss_results)} RSS = {len(merged)} for '{search_term}'")
    return merged

CONFIG_PATH = "config.json"
DATA_PATH = "data/queue.json"
HISTORY_PATH = "data/history.json"

_scheduler = None
_queue_lock = threading.Lock()
_schedules_lock = threading.Lock()
_process_running = threading.Lock()  # Prevents concurrent process_queue runs

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)

def load_queue():
    try:
        with open(DATA_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_queue(queue):
    with open(DATA_PATH, "w") as f:
        json.dump(queue, f, indent=2)

def load_history():
    try:
        with open(HISTORY_PATH) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_history(history):
    with open(HISTORY_PATH, "w") as f:
        json.dump(history, f, indent=2)

def is_in_history(show_name, season, episode):
    """Check if this episode has already been downloaded."""
    history = load_history()
    key = f"{show_name}_S{season:02d}E{episode:02d}"
    return key in history

def add_to_history(show_name, season, episode, quality, host, search_term, file_size_mb=0, hours_to_appear=None, release_name=None, source="auto"):
    """Record a successfully downloaded episode permanently."""
    history = load_history()
    key = f"{show_name}_S{season:02d}E{episode:02d}"
    history[key] = {
        "show_name": show_name,
        "season": season,
        "episode": episode,
        "quality": quality,
        "host": host,
        "search_term": search_term,
        "release_name": release_name or "",
        "file_size_mb": file_size_mb or 0,
        "hours_to_appear": hours_to_appear,
        "source": source,
        "downloaded_at": datetime.now().isoformat()
    }
    save_history(history)
    logger.info(f"Added to history: {key}")

def get_predicted_hours(show_name):
    """Predict how many hours until episode appears on rlsbb based on history."""
    history = load_history()
    gaps = [v["hours_to_appear"] for v in history.values()
            if v.get("show_name") == show_name and v.get("hours_to_appear") is not None]
    if not gaps:
        return None
    return round(sum(gaps) / len(gaps), 1)

def get_current_interval(show_name=None):
    config = load_config()
    now_dt = datetime.now()
    now = now_dt.strftime("%H:%M")
    # Israeli week: 0=Sun, 1=Mon, 2=Tue, 3=Wed, 4=Thu, 5=Fri, 6=Sat
    # Python isoweekday: 1=Mon...7=Sun, remap: iso % 7 = 0=Sun...6=Sat
    today_idx = now_dt.isoweekday() % 7
    active_days = config.get("active_days", [0, 1, 2, 3, 4, 5, 6])
    inactive_fallback = config.get("inactive_day_interval_minutes", 360)
    if today_idx not in active_days:
        return inactive_fallback
    show_schedules = load_show_schedules()
    if show_name and show_name in show_schedules:
        windows = show_schedules[show_name].get("windows", [])
    else:
        windows = config["global_schedule"]["windows"]
    for window in windows:
        if window["start_time"] <= now <= window["end_time"]:
            return window["interval_minutes"]
    if windows:
        return windows[-1]["interval_minutes"]
    return 60

def add_to_queue(show_name, season, episode, search_term, air_date):
    """Add a show episode to the queue, skip if already in history."""
    if is_in_history(show_name, season, episode):
        logger.info(f"Skipping {show_name} S{season:02d}E{episode:02d} - already in download history.")
        return None

    # Season premiere detection - check if this is a new season
    if episode == 1 and season > 1:
        history = load_history()
        prev_season_key = f"{show_name}_S{season-1:02d}E"
        had_prev_season = any(k.startswith(prev_season_key) for k in history)
        if had_prev_season:
            try:
                from notifications import notify_pushover
                notify_pushover(
                    f"DDLBot - New Season!",
                    f"{show_name} Season {season} has started! S{season:02d}E01 is now queued."
                )
                logger.info(f"Season premiere notification sent for {show_name} S{season:02d}")
            except Exception as e:
                logger.warning(f"Season premiere notification failed: {e}")
            # New season = rescan xREL profile to get updated groups and timing
            try:
                import threading
                def _rescan(sn=show_name):
                    try:
                        from xrel import get_show_xrel_profile
                        profile = get_show_xrel_profile(sn, episodes=1)
                        if profile and profile.get("typical_release_hour") is not None:
                            s = load_show_schedules()
                            if sn not in s:
                                s[sn] = {}
                            s[sn]["xrel_profile"] = {
                                "typical_release_hour": profile["typical_release_hour"],
                                "groups": profile["groups"],
                                "qualities": profile["qualities"],
                                "episodes_scanned": profile["episodes_scanned"],
                                "scanned_at": datetime.now().isoformat()
                            }
                            s[sn]["air_hour"] = profile["typical_release_hour"]
                            s[sn]["air_hour_is_local"] = True
                            top_groups = sorted(profile["groups"].keys(),
                                key=lambda g: profile["groups"][g]["count"], reverse=True)[:3]
                            for i, g in enumerate(top_groups, 1):
                                s[sn][f"pref_group_{i}"] = g
                            save_show_schedules(s)
                            logger.info(f"New season xREL rescan complete for {sn}")
                    except Exception as e:
                        logger.warning(f"New season xREL rescan failed for {sn}: {e}")
                t = threading.Thread(target=_rescan)
                t.daemon = True
                t.start()
            except Exception as e:
                logger.warning(f"New season xREL rescan trigger failed: {e}")

    with _queue_lock:
        queue = load_queue()
        key = f"{show_name}_S{season:02d}E{episode:02d}"
        if key not in queue:
            # Calculate when this item should become visible on dashboard
            search_start = get_search_start_time(show_name, air_date) if air_date else datetime.now()
            visible_from = search_start.isoformat() if search_start > datetime.now() else datetime.now().isoformat()
            queue[key] = {
                "show_name": show_name,
                "season": season,
                "episode": episode,
                "search_term": search_term,
                "air_date": air_date,
                "status": "searching",
                "visible_from": visible_from,
                "quality_found": None,
                "host_used": None,
                "added_at": datetime.now().isoformat(),
                "first_found_at": None,
                "sent_at": None,
                "fallback_after": None,
                "give_up_after": (datetime.now() + timedelta(days=load_config().get("search_for_days_after_airing", 3))).isoformat(),
                "attempts": 0,
                "log": []
            }
            save_queue(queue)
            logger.info(f"Added to queue: {key}")
            # If show has no xREL profile yet, scan in background
            schedules = load_show_schedules()
            if not schedules.get(show_name, {}).get("xrel_profile"):
                import threading
                def _scan_profile(sn=show_name):
                    try:
                        from xrel import get_show_xrel_profile
                        profile = get_show_xrel_profile(sn, episodes=3)
                        if profile and profile.get("typical_release_hour") is not None:
                            s = load_show_schedules()
                            if sn not in s:
                                s[sn] = {}
                            s[sn]["xrel_profile"] = {
                                "typical_release_hour": profile["typical_release_hour"],
                                "groups": profile["groups"],
                                "qualities": profile["qualities"],
                                "episodes_scanned": profile["episodes_scanned"],
                                "scanned_at": datetime.now().isoformat()
                            }
                            if profile.get("typical_release_hour") is not None:
                                s[sn]["air_hour"] = profile["typical_release_hour"]
                                s[sn]["air_hour_is_local"] = True
                            if profile.get("typical_day_offset") is not None:
                                s[sn]["xrel_day_offset"] = profile["typical_day_offset"]
                            top_groups = sorted(profile["groups"].keys(),
                                key=lambda g: profile["groups"][g]["count"], reverse=True)[:3]
                            for i, g in enumerate(top_groups, 1):
                                s[sn][f"pref_group_{i}"] = g
                            save_show_schedules(s)
                            # Update visible_from in queue
                            with _queue_lock:
                                q = load_queue()
                                if key in q:
                                    new_start = get_search_start_time(sn, air_date) if air_date else datetime.now()
                                    if new_start > datetime.now():
                                        q[key]["visible_from"] = new_start.isoformat()
                                        q[key]["status"] = "waiting"
                                        q[key]["air_time_cleared"] = None
                                        save_queue(q)
                            logger.info(f"Auto xREL profile scan complete for {sn}: {profile['typical_release_hour']}h local")
                    except Exception as e:
                        logger.warning(f"Auto xREL profile scan failed for {sn}: {e}")
                t = threading.Thread(target=_scan_profile)
                t.daemon = True
                t.start()
        return key


SHOW_SCHEDULES_PATH = "data/show_schedules.json"

def load_show_schedules():
    with _schedules_lock:
        try:
            with open(SHOW_SCHEDULES_PATH) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

def save_show_schedules(schedules):
    with _schedules_lock:
        with open(SHOW_SCHEDULES_PATH, "w") as f:
            json.dump(schedules, f, indent=2)

def get_show_config(show_name):
    schedules = load_show_schedules()
    return schedules.get(show_name, {})

def save_show_config(show_name, config_data):
    schedules = load_show_schedules()
    existing = schedules.get(show_name, {})
    # Preserve fields not managed by the edit form
    preserved = ["xrel_profile", "xrel_day_offset", "air_hour_is_local",
                 "status", "hiatus_since", "skipped_episodes", "paused",
                 "scanned_at", "last_checked", "manual_download", "network"]
    merged = dict(existing)
    merged.update(config_data)
    # Restore preserved fields if they were in existing but not in new data
    for field in preserved:
        if field in existing and (field not in config_data or config_data.get(field) is None):
            merged[field] = existing[field]
    # Special case: if air_hour was explicitly set in form, mark as local
    if config_data.get("air_hour") is not None:
        merged["air_hour_is_local"] = True
    # Allow explicit None to clear xrel_day_offset
    if "xrel_day_offset" in config_data and config_data["xrel_day_offset"] is not None:
        merged["xrel_day_offset"] = config_data["xrel_day_offset"]
    schedules[show_name] = merged
    save_show_schedules(schedules)


def set_show_status(show_name, status):
    """Set show status: active, hiatus, or ended."""
    cfg = get_show_config(show_name)
    cfg["status"] = status
    if status == "hiatus":
        cfg["hiatus_since"] = datetime.now().isoformat()
    elif status == "active":
        cfg.pop("hiatus_since", None)
    save_show_config(show_name, cfg)

def skip_episode(show_name, season, episode):
    cfg = get_show_config(show_name)
    ep_key = f"S{season:02d}E{episode:02d}"
    skipped = cfg.get("skipped_episodes", [])
    if ep_key not in skipped:
        skipped.append(ep_key)
    cfg["skipped_episodes"] = skipped
    save_show_config(show_name, cfg)
    # Remove from queue immediately
    with _queue_lock:
        queue = load_queue()
        key = f"{show_name}_{ep_key}"
        if key in queue:
            del queue[key]
            save_queue(queue)

def toggle_pause(show_name):
    cfg = get_show_config(show_name)
    cfg["paused"] = not cfg.get("paused", False)
    save_show_config(show_name, cfg)
    return cfg["paused"]

def process_queue():
    """Main check cycle. Uses _process_running lock to prevent concurrent runs."""
    if not _process_running.acquire(blocking=False):
        logger.debug("process_queue already running - skipping concurrent call")
        return
    try:
        from jdownloader import send_to_jdownloader

        config = load_config()
        quality_order = config["quality_priority"]["order"]
        fallback_wait = config["quality_priority"]["fallback_wait_minutes"]

        with _queue_lock:
            queue = load_queue()
            changed = False
            now = datetime.now()

            # Remove sent items after 15 minutes (before main loop)
            # Also run finale detection here - safely after send is confirmed complete
            for k in list(queue.keys()):
                v = queue[k]
                if v.get("status") == "sent" and v.get("sent_at"):
                    try:
                        sent_at = datetime.fromisoformat(v["sent_at"])
                        if (now - sent_at).total_seconds() > 900:
                            # Run finale detection before removing
                            try:
                                show_cfg2 = load_show_schedules().get(v["show_name"], {})
                                if show_cfg2.get("finale_detection", True) and not v.get("finale_checked"):
                                    from tmdb import get_watchlist, get_tmdb_params
                                    import requests as _req
                                    found_next = False
                                    try:
                                        p = get_tmdb_params()
                                        wl = get_watchlist()
                                        show_match = next((s for s in wl if s.get("name","").lower() == v["show_name"].lower()), None)
                                        if show_match:
                                            r = _req.get(f"https://api.themoviedb.org/3/tv/{show_match['id']}",
                                                params={"api_key": p["api_key"]}, timeout=10)
                                            next_ep_data = r.json().get("next_episode_to_air")
                                            if next_ep_data:
                                                found_next = True
                                    except Exception:
                                        found_next = True  # Assume not finale if check fails
                                    if not found_next:
                                        schedules = load_show_schedules()
                                        schedules.setdefault(v["show_name"], {})
                                        schedules[v["show_name"]]["status"] = "hiatus"
                                        schedules[v["show_name"]]["hiatus_since"] = datetime.now().isoformat()
                                        save_show_schedules(schedules)
                                        try:
                                            history_data = load_history()
                                            season_eps = [h for h in history_data.values()
                                                         if h.get("show_name") == v["show_name"]
                                                         and h.get("season") == v["season"]]
                                            ep_count = len(season_eps)
                                            season_gb = round(sum(h.get("file_size_mb",0) for h in season_eps) / 1024, 1)
                                            finale_msg = (f"{v['show_name']} S{v['season']:02d}E{v['episode']:02d} "
                                                         f"— Season finale! {ep_count} episodes, {season_gb} GB. Moving to Hiatus.")
                                        except Exception:
                                            finale_msg = f"{v['show_name']} looks like the season finale! Moving to Hiatus."
                                        from notifications import notify_pushover
                                        notify_pushover("DDLBot - Season Complete 🎬", finale_msg)
                                        logger.info(f"Finale detected for {v['show_name']} - moved to hiatus")
                            except Exception as fe:
                                logger.warning(f"Finale detection failed: {fe}")
                            del queue[k]
                            changed = True
                            logger.debug(f"Queue: auto-removed sent item {k} after 15min")
                    except Exception:
                        pass

            for key, item in queue.items():
                if item["status"] in ("failed", "expired", "skipped"):
                    continue

                now = datetime.now()
                is_preferred = False  # always initialize - prevents UnboundLocalError across all code paths

                # Check if show is paused/hiatus/ended
                show_schedules = load_show_schedules()
                show_cfg = show_schedules.get(item["show_name"], {})
                quality_order = config["quality_priority"]["order"]

                # Handle upgrade monitoring
                if item["status"] == "upgrade_monitoring":
                    until = item.get("upgrade_check_until")
                    last_check = item.get("upgrade_last_check")
                    if until and now >= datetime.fromisoformat(until):
                        item["status"] = "sent"
                        item["sent_at"] = now.isoformat()
                        item["log"].append(f"[{now.strftime('%H:%M:%S')}] Upgrade window elapsed, keeping current quality")
                        changed = True
                        continue
                    # Check every 3 hours
                    if last_check and (now - datetime.fromisoformat(last_check)).total_seconds() < 10800:
                        continue
                    item["upgrade_last_check"] = now.isoformat()
                    preferred_quality = show_cfg.get("quality", quality_order[0])
                    alias = show_cfg.get("search_alias")
                    if alias:
                        search_term = f"{alias} S{item['season']:02d}E{item['episode']:02d}"
                    else:
                        search_term = item["search_term"]
                    upgrade_results = search_rlsbb_with_rss(search_term)
                    blacklist = [g.strip().lower() for g in config.get("group_blacklist", []) if g.strip()]
                    if blacklist:
                        upgrade_results = [r for r in upgrade_results if not any(b in r.get("title","").lower() for b in blacklist)]
                    better = [r for r in upgrade_results if r["quality"] == preferred_quality]
                    if better:
                        best_upgrade = better[0]
                        link = best_upgrade["links"][0]["url"] if best_upgrade.get("links") else None
                        if link:
                            success = send_to_jdownloader(link, show_name=item["show_name"],
                                episode_info=f"S{item['season']:02d}E{item['episode']:02d}")
                            if success:
                                item["status"] = "sent"
                                item["quality_found"] = preferred_quality
                                item["host_used"] = best_upgrade["links"][0]["host"]
                                item["log"].append(f"[{now.strftime('%H:%M:%S')}] UPGRADED to {preferred_quality}!")
                                add_to_history(item["show_name"], item["season"], item["episode"],
                                    preferred_quality, best_upgrade["links"][0]["host"],
                                    item["search_term"], best_upgrade.get("file_size_mb", 0),
                                    release_name=best_upgrade.get("title", ""))
                                # Delete lower quality file from Downloads
                                try:
                                    delete_lower_quality_file(item["show_name"], item["season"], item["episode"], preferred_quality)
                                except Exception as de:
                                    logger.warning(f"Could not delete lower quality file: {de}")
                                try:
                                    from notifications import notify_pushover
                                    notify_pushover("DDLBot - Quality Upgrade!",
                                        f"{item['show_name']} S{item['season']:02d}E{item['episode']:02d} upgraded to {preferred_quality}!")
                                except Exception:
                                    pass
                    else:
                        item["log"].append(f"[{now.strftime('%H:%M:%S')}] Upgrade check: {preferred_quality} not yet available")
                    changed = True
                    continue

                if item["status"] == "sent":
                    continue
                show_status = show_cfg.get("status", "active")
                if show_status in ("hiatus", "ended"):
                    item["log"].append(f"[{now.strftime('%H:%M:%S')}] Show is {show_status} - skipping check.")
                    changed = True
                    continue

                # Manual download — skip searching, just remind on air day
                if show_cfg.get("manual_download"):
                    if item.get("status") not in ("sent", "skipped"):
                        item["status"] = "manual"
                        if not item.get("manual_reminded"):
                            try:
                                from notifications import notify_pushover
                                network = show_cfg.get("network", "streaming")
                                notify_pushover(
                                    "DDLBot - Manual Download Reminder",
                                    f"{item['show_name']} S{item['season']:02d}E{item['episode']:02d} is out on {network} — download manually"
                                )
                                item["manual_reminded"] = True
                                item["log"].append(f"[{now.strftime('%H:%M:%S')}] Manual download reminder sent")
                            except Exception:
                                pass
                        changed = True
                    continue

                # Air time awareness - don't search before show has aired
                air_date = item.get("air_date", "")
                if air_date and not item.get("air_time_cleared"):
                    search_start = get_search_start_time(item["show_name"], air_date)
                    if now < search_start:
                        item["log"].append(f"[{now.strftime('%H:%M:%S')}] Waiting for air time ({search_start.strftime('%a %b %d %H:%M')})")
                        item["status"] = "waiting"
                        changed = True
                        continue
                    else:
                        item["air_time_cleared"] = True

                if show_cfg.get("paused", False):
                    item["log"].append(f"[{now.strftime('%H:%M:%S')}] Show is paused - skipping check.")
                    changed = True
                    continue

                # Check if this specific episode is skipped
                skipped_eps = show_cfg.get("skipped_episodes", [])
                ep_key = f"S{item['season']:02d}E{item['episode']:02d}"
                if ep_key in skipped_eps:
                    item["status"] = "skipped"
                    item["log"].append(f"[{now.strftime('%H:%M:%S')}] Episode manually skipped.")
                    changed = True
                    continue

                # Check air_day_offset - don't process until N days after air date
                air_day_offset = show_cfg.get("air_day_offset", 0)
                if air_day_offset and item.get("air_date"):
                    try:
                        from datetime import date as date_cls
                        air_date = date_cls.fromisoformat(item["air_date"])
                        process_after = air_date + timedelta(days=air_day_offset)
                        if now.date() < process_after:
                            item["log"].append(f"[{now.strftime('%H:%M:%S')}] Waiting for air day offset ({air_day_offset}d) - will process from {process_after}.")
                            item["status"] = "waiting"
                            changed = True
                            continue
                    except Exception:
                        pass

                # Check if we have exceeded the search window
                give_up_after = item.get("give_up_after")
                if give_up_after and now >= datetime.fromisoformat(give_up_after):
                    item["status"] = "expired"
                    item["log"].append(f"[{now.strftime('%H:%M:%S')}] Search window expired - episode not found in time.")
                    logger.info(f"Expired: {key}")
                    changed = True
                    continue

                # Check not-found alert threshold
                not_found_alert_hours = show_cfg.get("not_found_alert_hours", config.get("not_found_alert_hours", 0))
                if not_found_alert_hours > 0 and item.get("added_at"):
                    added = datetime.fromisoformat(item["added_at"])
                    hours_elapsed = (now - added).total_seconds() / 3600
                    if hours_elapsed >= not_found_alert_hours and item.get("first_found_at") is None:
                        if not item.get("alert_sent"):
                            item["alert_sent"] = True
                            item["status"] = "not_found"
                            item["log"].append(f"[{now.strftime('%H:%M:%S')}] ALERT: Episode not found after {not_found_alert_hours} hours.")

                # Smart fallback: notify if preferred quality not found after 24h
                if item.get("added_at") and not item.get("quality_fallback_alert_sent"):
                    added = datetime.fromisoformat(item["added_at"])
                    hours_elapsed = (now - added).total_seconds() / 3600
                    preferred = show_cfg.get("quality", config["quality_priority"]["order"][0])
                    if hours_elapsed >= 24 and item.get("quality_found") and item.get("quality_found") != preferred:
                        item["quality_fallback_alert_sent"] = True
                        try:
                            from notifications import notify_pushover
                            notify_pushover(
                                "DDLBot - Quality Alert",
                                f"{item['show_name']} S{item['season']:02d}E{item['episode']:02d}: only {item['quality_found']} found after 24h. Preferred: {preferred}"
                            )
                        except Exception:
                            pass
                            logger.warning(f"Not found alert: {key}")
                            changed = True

                item["attempts"] += 1
                log_entry = f"[{now.strftime('%H:%M:%S')}] Check #{item['attempts']}"

                # Use search alias if set (alternative title support)
                alias = show_cfg.get("search_alias")
                if alias:
                    search_term_to_use = f"{alias} S{item['season']:02d}E{item['episode']:02d}"
                else:
                    search_term_to_use = item["search_term"]
                results = search_rlsbb_with_rss(search_term_to_use)

                # Apply global release group blacklist + reputation feed
                blacklist = [g.strip().lower() for g in config.get("group_blacklist", []) if g.strip()]
                rep_feed = load_reputation_feed()
                combined_blacklist = list(set(blacklist + rep_feed))
                if combined_blacklist:
                    results = [r for r in results if not any(b in r.get("title","").lower() for b in combined_blacklist)]

                if not results:
                    # Smart retry: search with show name only (catches differently named releases)
                    if " S" in item["search_term"] and not item.get("broad_search_tried"):
                        show_only = item["show_name"]
                        broad_results = search_rlsbb_with_rss(show_only)
                        if blacklist:
                            broad_results = [r for r in broad_results if not any(b in r.get("title","").lower() for b in blacklist)]
                        # Only keep results that match the episode number
                        ep_str = f"S{item['season']:02d}E{item['episode']:02d}".lower()
                        broad_results = [r for r in broad_results if ep_str in r.get("title","").lower()]
                        if broad_results:
                            results = broad_results
                            item["broad_search_tried"] = True
                            item["log"].append(log_entry + f" - found via broad search: {results[0].get('title','')[:50]}")
                        else:
                            item["broad_search_tried"] = True
                            item["log"].append(log_entry + " - nothing found yet (tried broad search)")
                            changed = True
                            continue
                    else:
                        item["log"].append(log_entry + " - nothing found yet")
                        changed = True
                        continue

                # Check per-show quality override
                preferred_quality = show_cfg.get("quality", quality_order[0])

                if item["first_found_at"] is None:
                    item["first_found_at"] = now.isoformat()

                # --- Preferred group logic ---
                pref_groups = [g.strip().lower() for g in [
                    show_cfg.get("pref_group_1", ""),
                    show_cfg.get("pref_group_2", ""),
                    show_cfg.get("pref_group_3", "")
                ] if g.strip()]
                hours_since_found = (now - datetime.fromisoformat(item["first_found_at"])).total_seconds() / 3600 if item.get("first_found_at") else 0

                def title_has_group(title, groups):
                    tl = title.lower()
                    return any(g in tl for g in groups)

                if pref_groups:
                    # Check if any result matches a preferred group at preferred quality
                    pref_results = [r for r in results
                                   if title_has_group(r.get("title",""), pref_groups)
                                   and r["quality"] == preferred_quality]
                    if pref_results:
                        # Preferred group found → download immediately
                        best = pref_results[0]
                        should_send = True
                        item["log"].append(log_entry + f" - preferred group found, downloading immediately ({best['quality']})")
                    else:
                        # No preferred group — wait 1 hour then grab anything
                        if hours_since_found >= 1.0:
                            quality_results = [r for r in results if r["quality"] == preferred_quality]
                            best = quality_results[0] if quality_results else results[0]
                            should_send = True
                            item["log"].append(log_entry + f" - no preferred group after 1h, taking best available ({best['quality']})")
                        else:
                            item["log"].append(log_entry + f" - waiting for preferred group ({'+'.join(pref_groups)}) at {preferred_quality} ({hours_since_found:.1f}h elapsed)")
                            item["status"] = "waiting"
                            changed = True
                            continue
                else:
                    # No preferred groups - smart fallback logic
                    fallback_wait = show_cfg.get("fallback_wait_minutes", config["quality_priority"]["fallback_wait_minutes"])
                    best = results[0]
                    is_preferred = best["quality"] == preferred_quality

                    if is_preferred:
                        should_send = True
                    else:
                        # Check smart quality prediction
                        should_wait, reason = get_quality_upgrade_prediction(
                            item["show_name"], best["quality"], preferred_quality)

                        if should_wait is False:
                            # History says preferred quality rarely appears - take what we have
                            should_send = True
                            item["log"].append(log_entry + f" - smart advisor: {reason}")
                        else:
                            # Wait using fallback timer
                            if item["fallback_after"] is None:
                                item["fallback_after"] = (now + timedelta(minutes=fallback_wait)).isoformat()
                            fallback_time_passed = now >= datetime.fromisoformat(item["fallback_after"])
                            should_send = fallback_time_passed
                            if not should_send:
                                advice = f" | advisor: {reason}" if reason and should_wait else ""
                                item["log"].append(log_entry + f" - found {best['quality']}, waiting for {preferred_quality}{advice}")
                                item["status"] = "waiting"
                                item["quality_found"] = best["quality"]
                                changed = True
                                continue

                current_quality = best["quality"]

                if should_send and best["links"]:
                    # Check for duplicate file in Downloads folder
                    dupes = check_duplicate_file(item["show_name"], item["season"], item["episode"])
                    if dupes:
                        # Only skip if existing file is same or better quality
                        existing_quality = detect_quality_from_filename(dupes[0])
                        quality_rank = {"2160p": 4, "1080p": 3, "720p": 2, "480p": 1, "unknown": 0}
                        existing_rank = quality_rank.get(existing_quality, 0)
                        new_rank = quality_rank.get(current_quality, 0)
                        if existing_rank >= new_rank:
                            item["log"].append(log_entry + f" - DUPLICATE FOUND: {dupes[0].split('/')[-1]} ({existing_quality}) - skipping send")
                            item["status"] = "sent"
                            item["quality_found"] = existing_quality
                            add_to_history(item["show_name"], item["season"], item["episode"],
                                existing_quality, "duplicate", item["search_term"], best.get("file_size_mb", 0),
                                release_name=best.get("title", ""))
                            changed = True
                            continue
                        else:
                            item["log"].append(log_entry + f" - existing {existing_quality} found but new quality {current_quality} is better - proceeding")
                    # Health check links before sending
                    live_link = get_best_live_link(best["links"])
                    if not live_link:
                        item["log"].append(log_entry + " - all links appear dead, will retry")
                        changed = True
                        continue
                    best_link = live_link["url"]
                    best_host = live_link["host"]
                    # Check rapidgator is up before sending
                    if live_link["host"] == "rapidgator":
                        try:
                            from real_debrid import is_rapidgator_up
                            rg_up = is_rapidgator_up()
                            if rg_up is False:
                                item["log"].append(log_entry + " - rapidgator currently down on Real-Debrid, will retry")
                                logger.warning("Real-Debrid: rapidgator is down - delaying send")
                                changed = True
                                continue
                        except Exception as rde:
                            logger.debug(f"RD status check skipped: {rde}")
                    # Auto-retry JDownloader send up to 3 times
                    success = False
                    for attempt in range(3):
                        success = send_to_jdownloader(
                            best_link,
                            show_name=item["show_name"],
                            episode_info=f"S{item['season']:02d}E{item['episode']:02d}"
                        )
                        if success:
                            break
                        if attempt < 2:
                            import time
                            time.sleep(30)
                            logger.info(f"JDownloader send failed, retrying ({attempt+2}/3)...")
                    if success:
                        item["status"] = "sent"
                        item["quality_found"] = current_quality
                        item["host_used"] = best_host
                        item["sent_at"] = now.isoformat()
                        item["jd_fail_count"] = 0
                        item["visible_from"] = None  # Clear so sent items always show
                        reason = "preferred quality" if is_preferred else "fallback after wait"
                        item["log"].append(log_entry + f" - SENT ({current_quality} via {item['host_used']}, {reason})")
                        # Save immediately so concurrent process_queue calls see "sent" status
                        save_queue(queue)
                        hours_to_appear = None
                        if item.get("added_at") and item.get("first_found_at"):
                            added = datetime.fromisoformat(item["added_at"])
                            found = datetime.fromisoformat(item["first_found_at"])
                            hours_to_appear = round((found - added).total_seconds() / 3600, 1)
                        add_to_history(
                            item["show_name"], item["season"], item["episode"],
                            current_quality, item["host_used"], item["search_term"],
                            best.get("file_size_mb", 0), hours_to_appear,
                            release_name=best.get("title", "")
                        )
                        # Delete lower quality file if this is an upgrade
                        try:
                            delete_lower_quality_file(item["show_name"], item["season"], item["episode"], current_quality)
                        except Exception as de:
                            logger.warning(f"Could not delete lower quality file: {de}")
                        # Track release group reliability
                        try:
                            import json, os
                            REL_PATH = "data/group_reliability.json"
                            try:
                                with open(REL_PATH) as rf:
                                    reliability = json.load(rf)
                            except:
                                reliability = {}
                            group = best.get("title","").split("-")[-1].strip() if "-" in best.get("title","") else ""
                            if group:
                                if group not in reliability:
                                    reliability[group] = {"success": 0, "total": 0}
                                reliability[group]["success"] += 1
                                reliability[group]["total"] += 1
                            with open(REL_PATH, "w") as rf:
                                json.dump(reliability, rf, indent=2)
                        except Exception:
                            pass
                        # Start upgrade monitoring if lower quality was sent
                        if current_quality != preferred_quality:
                            item["status"] = "upgrade_monitoring"
                            item["upgrade_check_until"] = (now + timedelta(hours=12)).isoformat()
                            item["upgrade_last_check"] = now.isoformat()
                            item["log"].append(log_entry + f" - monitoring for {preferred_quality} upgrade for 12h")
                        try:
                            from tmdb import mark_episode_watched_tmdb
                            mark_episode_watched_tmdb(item["show_name"], item["season"], item["episode"])
                        except Exception as me:
                            logger.warning("Could not mark watched on TMDB: " + str(me))
                        # Trakt integration
                        try:
                            from trakt import mark_collection, mark_watched, get_watched_mode, is_configured
                            if is_configured():
                                mark_collection(item["show_name"], item["season"], item["episode"])
                                if get_watched_mode() == "auto":
                                    mark_watched(item["show_name"], item["season"], item["episode"])
                        except Exception as te:
                            logger.warning(f"Trakt error: {te}")
                        try:
                            from notifications import notify
                            notify(item["show_name"], item["season"], item["episode"],
                                   current_quality, item["host_used"])
                        except Exception as ne:
                            logger.warning("Notification failed: " + str(ne))

                    else:
                        item["jd_fail_count"] = item.get("jd_fail_count", 0) + 1
                        item["log"].append(log_entry + f" - found {current_quality} but JDownloader send failed after 3 attempts (fail #{item['jd_fail_count']})")
                else:
                    wait_remaining = ""
                    if item["fallback_after"]:
                        remaining = datetime.fromisoformat(item["fallback_after"]) - now
                        mins = int(remaining.total_seconds() / 60)
                        wait_remaining = f", fallback in {max(0,mins)} min"
                    item["log"].append(log_entry + f" - found {current_quality}, waiting for {preferred_quality}{wait_remaining}")
                    item["status"] = "waiting"
                    item["quality_found"] = current_quality

                changed = True

            if changed:
                save_queue(queue)

    finally:
        _process_running.release()


def clear_queue_item(show_name, season, episode):
    """Remove a specific item from the queue."""
    with _queue_lock:
        queue = load_queue()
        key = f"{show_name}_S{season:02d}E{episode:02d}"
        if key in queue:
            del queue[key]
            save_queue(queue)

def process_queue_for_show(show_name):
    """Run an immediate check for a specific show only."""
    from jdownloader import send_to_jdownloader

    config = load_config()
    quality_order = config["quality_priority"]["order"]
    show_schedules = load_show_schedules()

    with _queue_lock:
        queue = load_queue()
        changed = False

        for key, item in queue.items():
            if item["show_name"] != show_name:
                continue
            if item["status"] in ("sent", "failed", "expired", "skipped"):
                continue

            now = datetime.now()
            show_cfg = show_schedules.get(item["show_name"], {})
            preferred_quality = show_cfg.get("quality", quality_order[0])
            fallback_wait = show_cfg.get("fallback_wait_minutes", config["quality_priority"]["fallback_wait_minutes"])

            item["attempts"] += 1
            log_entry = f"[{now.strftime('%H:%M:%S')}] Manual check #{item['attempts']}"

            alias = show_cfg.get("search_alias")
            search_term_to_use = f"{alias} S{item['season']:02d}E{item['episode']:02d}" if alias else item["search_term"]
            results = search_rlsbb_with_rss(search_term_to_use)

            # Apply global release group blacklist + reputation feed
            blacklist = [g.strip().lower() for g in config.get("group_blacklist", []) if g.strip()]
            rep_feed = load_reputation_feed()
            combined_blacklist = list(set(blacklist + rep_feed))
            if combined_blacklist:
                results = [r for r in results if not any(b in r.get("title","").lower() for b in combined_blacklist)]

            if not results:
                # Smart retry: search with show name only (catches differently named releases)
                if " S" in item["search_term"] and not item.get("broad_search_tried"):
                    show_only = item["show_name"]
                    broad_results = search_rlsbb_with_rss(show_only)
                    if blacklist:
                        broad_results = [r for r in broad_results if not any(b in r.get("title","").lower() for b in blacklist)]
                    # Only keep results that match the episode number
                    ep_str = f"S{item['season']:02d}E{item['episode']:02d}".lower()
                    broad_results = [r for r in broad_results if ep_str in r.get("title","").lower()]
                    if broad_results:
                        results = broad_results
                        item["broad_search_tried"] = True
                        item["log"].append(log_entry + f" - found via broad search: {results[0].get('title','')[:50]}")
                    else:
                        item["broad_search_tried"] = True
                        item["log"].append(log_entry + " - nothing found yet (tried broad search)")
                        changed = True
                        continue
                else:
                    item["log"].append(log_entry + " - nothing found yet")
                    changed = True
                    continue

            best = results[0]
            current_quality = best["quality"]

            if item["first_found_at"] is None and current_quality != "unknown":
                item["first_found_at"] = now.isoformat()
                item["fallback_after"] = (now + timedelta(minutes=fallback_wait)).isoformat()

            is_preferred = current_quality == preferred_quality
            fallback_time_passed = False
            if item["fallback_after"]:
                fallback_time_passed = now >= datetime.fromisoformat(item["fallback_after"])

            should_send = is_preferred or fallback_time_passed

            if should_send and best["links"]:
                best_link = best["links"][0]["url"]
                success = send_to_jdownloader(
                    best_link,
                    show_name=item["show_name"],
                    episode_info=f"S{item['season']:02d}E{item['episode']:02d}"
                )
                if success:
                    item["status"] = "sent"
                    item["quality_found"] = current_quality
                    item["host_used"] = best["links"][0]["host"]
                    item["sent_at"] = now.isoformat()
                    item["jd_fail_count"] = 0
                    item["log"].append(log_entry + f" - SENT ({current_quality} via {item['host_used']})")
                    add_to_history(item["show_name"], item["season"], item["episode"],
                                   current_quality, item["host_used"], item["search_term"],
                                   best.get("file_size_mb", 0))
                    try:
                        from tmdb import mark_episode_watched_tmdb
                        mark_episode_watched_tmdb(item["show_name"], item["season"], item["episode"])
                    except Exception as me:
                        logger.warning("Could not mark watched on TMDB: " + str(me))
                    try:
                        from trakt import mark_collection, mark_watched, get_watched_mode, is_configured
                        if is_configured():
                            mark_collection(item["show_name"], item["season"], item["episode"])
                            if get_watched_mode() == "auto":
                                mark_watched(item["show_name"], item["season"], item["episode"])
                    except Exception as te:
                        logger.warning(f"Trakt error: {te}")
                    try:
                        from notifications import notify
                        notify(item["show_name"], item["season"], item["episode"],
                               current_quality, item["host_used"])
                    except Exception as ne:
                        logger.warning("Notification failed: " + str(ne))

                else:
                    item["log"].append(log_entry + f" - found {current_quality} but JDownloader send failed")
            else:
                item["log"].append(log_entry + f" - found {current_quality}, waiting for {preferred_quality}")
                item["status"] = "waiting"
                item["quality_found"] = current_quality

            changed = True

        if changed:
            save_queue(queue)


def run_auto_sync():
    """Top-level auto-sync function - runs daily to queue today's episodes from TMDB."""
    logger.info("Auto-sync: fetching today's shows from TMDB...")
    try:
        from tmdb import get_shows_for_date as tmdb_get_shows, get_watchlist, get_tmdb_params
        from datetime import date, timedelta
        import requests as _req

        # First: check shows airing in next 3 days and restore from hiatus/premiere_upcoming
        # Also restore premiere_upcoming shows when S01E01 appears
        p = get_tmdb_params()
        schedules = load_show_schedules()
        watchlist = get_watchlist()
        for show in watchlist:
            show_name = show.get("name", "")
            cfg = schedules.get(show_name, {})
            if cfg.get("status") != "hiatus":
                continue
            try:
                r = _req.get(f"https://api.themoviedb.org/3/tv/{show['id']}",
                    params={"api_key": p["api_key"]}, timeout=10)
                data = r.json()
                next_ep = data.get("next_episode_to_air")
                if next_ep and next_ep.get("air_date"):
                    air_date = date.fromisoformat(next_ep["air_date"])
                    days_until = (air_date - date.today()).days
                    if 0 <= days_until <= 3:
                        set_show_status(show_name, "active")
                        logger.info(f"Auto-restored from hiatus (airing in {days_until}d): {show_name}")
                        try:
                            from notifications import notify_pushover
                            notify_pushover("DDLBot - Show Returning Soon!",
                                f"{show_name} returns in {days_until} day(s)! S{next_ep['season_number']:02d}E{next_ep['episode_number']:02d} on {next_ep['air_date']}.")
                        except Exception:
                            pass
            except Exception:
                pass

        # Then: queue today's episodes
        shows = tmdb_get_shows(date.today())
        # Also check tomorrow's shows - some pre the day after US air date
        from datetime import timedelta
        tomorrow_shows = tmdb_get_shows(date.today() + timedelta(days=1))
        all_shows = shows + [s for s in tomorrow_shows
                            if f"{s['name']}_{s['season']:02d}_{s['episode']:02d}" not in
                            {f"{x['name']}_{x['season']:02d}_{x['episode']:02d}" for x in shows}]

        added = 0
        skipped = 0
        for show in all_shows:
            # Queue if pre is within next 24 hours (shows in Upcoming accordion until pre time)
            search_start = get_search_start_time(show["name"], show.get("air_date", ""))
            if search_start.date() > date.today() + timedelta(days=1):
                logger.info(f"Auto-sync: skipping {show['name']} S{show['season']:02d}E{show['episode']:02d} - pre expected {search_start.date()}")
                skipped += 1
                continue
            key = add_to_queue(
                show["name"], show["season"], show["episode"],
                show["search_term"], show.get("air_date", "")
            )
            if key:
                added += 1
        logger.info(f"Auto-sync complete: {added} show(s) added, {skipped} skipped (pre beyond tomorrow).")

        # Auto-detect shows waiting for S01E01 and set to "premiere_upcoming"
        try:
            from tmdb import get_watchlist, get_tmdb_params
            import requests as _req
            p = get_tmdb_params()
            schedules = load_show_schedules()
            watchlist = get_watchlist()
            for show in watchlist:
                show_name = show.get("name", "")
                cfg = schedules.get(show_name, {})
                # Skip shows already in hiatus, ended, or premiere_upcoming
                if cfg.get("status") in ("hiatus", "ended", "premiere_upcoming"):
                    continue
                # Check if show has ever aired (first_air_date exists and S01E01 has aired)
                try:
                    show_id = show.get("id")
                    ep_r = _req.get(f"https://api.themoviedb.org/3/tv/{show_id}/season/1/episode/1",
                        params={"api_key": p["api_key"]}, timeout=8)
                    ep_data = ep_r.json()
                    air_date_str = ep_data.get("air_date", "")
                    if not air_date_str:
                        # No S01E01 yet - set to premiere_upcoming
                        if show_name not in schedules:
                            schedules[show_name] = {}
                        schedules[show_name]["status"] = "hiatus"
                        schedules[show_name]["premiere_upcoming"] = True
                        schedules[show_name]["hiatus_since"] = datetime.now().isoformat()
                        logger.info(f"Auto-sync: {show_name} moved to hiatus (premiere upcoming - S01E01 not yet aired)")
                    else:
                        air_date = datetime.strptime(air_date_str, "%Y-%m-%d").date()
                        if air_date > date.today():
                            # S01E01 not yet aired
                            if show_name not in schedules:
                                schedules[show_name] = {}
                            schedules[show_name]["status"] = "hiatus"
                            schedules[show_name]["premiere_upcoming"] = True
                            schedules[show_name]["premiere_date"] = air_date_str
                            schedules[show_name]["hiatus_since"] = datetime.now().isoformat()
                            logger.info(f"Auto-sync: {show_name} moved to hiatus (premiere upcoming - S01E01 airs {air_date_str})")
                except Exception:
                    pass
            save_show_schedules(schedules)
        except Exception as e:
            logger.warning(f"Premiere detection failed: {e}")

        # Pogdesign->TMDB sync disabled - TMDB watchlist managed directly
        # Episode discovery via TMDB watchlist

        # Auto-detect canceled shows: TMDB status="Canceled" + 100 days since last episode
        try:
            import requests as _req
            from tmdb import get_watchlist, get_tmdb_params
            p = get_tmdb_params()
            schedules = load_show_schedules()
            watchlist = get_watchlist()
            for show in watchlist:
                show_name = show.get("name", "")
                cfg = schedules.get(show_name, {})
                if cfg.get("status") == "ended":
                    continue
                try:
                    show_id = show.get("id")
                    r = _req.get(f"https://api.themoviedb.org/3/tv/{show_id}",
                        params={"api_key": p["api_key"]}, timeout=8)
                    data = r.json()
                    if data.get("status") != "Canceled":
                        continue
                    last_ep = data.get("last_episode_to_air", {})
                    last_air_str = last_ep.get("air_date", "") if last_ep else ""
                    if not last_air_str:
                        continue
                    last_air = datetime.strptime(last_air_str, "%Y-%m-%d").date()
                    days_since = (date.today() - last_air).days
                    if days_since >= 100:
                        schedules.setdefault(show_name, {})
                        schedules[show_name]["status"] = "ended"
                        schedules[show_name]["ended_reason"] = "canceled"
                        schedules[show_name]["ended_at"] = datetime.now().isoformat()
                        save_show_schedules(schedules)
                        logger.info(f"Auto-sync: {show_name} marked as ended (canceled, {days_since}d since last episode)")
                        try:
                            from notifications import notify_pushover
                            notify_pushover("DDLBot - Show Canceled",
                                f"{show_name} has been canceled and marked as Ended ({days_since} days since last episode)")
                        except:
                            pass
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"Cancellation detection failed: {e}")

    except Exception as e:
        logger.error(f"Auto-sync failed: {e}")

def start_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        return
    _scheduler = BackgroundScheduler()

    def dynamic_check():
        interval = get_current_interval()
        process_queue()
        reschedule_checker(interval)

    def reschedule_checker(interval_minutes):
        if _scheduler.get_job("main_check"):
            _scheduler.remove_job("main_check")
        _scheduler.add_job(
            dynamic_check,
            trigger=IntervalTrigger(minutes=interval_minutes),
            id="main_check",
            replace_existing=True
        )
        logger.info(f"Next check in {interval_minutes} minutes.")

    initial_interval = get_current_interval()
    reschedule_checker(initial_interval)


    # Schedule daily auto-sync if configured
    def schedule_auto_sync():
        config = load_config()
        sync_time = config.get("auto_sync_time", "")
        if _scheduler.get_job("auto_sync"):
            _scheduler.remove_job("auto_sync")
        if sync_time:
            try:
                hour, minute = sync_time.split(":")
                from apscheduler.triggers.cron import CronTrigger
                _scheduler.add_job(
                    run_auto_sync,
                    trigger=CronTrigger(hour=int(hour), minute=int(minute)),
                    id="auto_sync",
                    replace_existing=True
                )
                logger.info(f"Auto-sync scheduled at {sync_time} daily.")
            except Exception as e:
                logger.error(f"Failed to schedule auto-sync: {e}")

    schedule_auto_sync()

    # Schedule daily log cleanup at 04:00
    from apscheduler.triggers.cron import CronTrigger
    _scheduler.add_job(cleanup_logs, trigger=CronTrigger(hour=4, minute=0),
                       id="log_cleanup", replace_existing=True)
    _scheduler.add_job(send_weekly_summary, trigger=CronTrigger(day_of_week="mon", hour=7, minute=30),
                       id="weekly_summary", replace_existing=True)
    _scheduler.add_job(check_show_return_dates, trigger=CronTrigger(day_of_week="mon", hour=7, minute=0),
                       id="return_date_check", replace_existing=True)
    _scheduler.add_job(update_pretime_learning, trigger=CronTrigger(day_of_week="mon", hour=6, minute=45),
                       id="pretime_learning", replace_existing=True)

    # Check if weekly summary was missed this week (e.g. DDLBot was restarted after 9am Sunday)
    try:
        from datetime import datetime, timedelta
        now = datetime.now()
        if now.weekday() == 6 and now.hour >= 9:  # Sunday after 9am
            history_path = "data/weekly_summary_last_run.txt"
            run_summary = True
            try:
                with open(history_path) as f:
                    last_run = datetime.fromisoformat(f.read().strip())
                    if (now - last_run).days < 1:
                        run_summary = False
            except:
                pass
            if run_summary:
                import threading
                def _run_summary():
                    send_weekly_summary()
                    with open(history_path, "w") as f:
                        f.write(datetime.now().isoformat())
                t = threading.Thread(target=_run_summary)
                t.daemon = True
                t.start()
                logger.info("Missed weekly summary detected - running now")
    except Exception as e:
        logger.warning(f"Weekly summary startup check failed: {e}")
    _scheduler.add_job(check_48h_no_download, trigger=CronTrigger(hour=10, minute=0),
                       id="no_download_check", replace_existing=True)
    _scheduler.add_job(check_rd_subscription, trigger=CronTrigger(hour=9, minute=0),
                       id="rd_subscription_check", replace_existing=True)
    _scheduler.add_job(recover_missed_episodes, trigger=CronTrigger(day_of_week="sun", hour=10, minute=0),
                       id="missed_recovery", replace_existing=True)
    _scheduler.add_job(send_morning_briefing, trigger=CronTrigger(hour=7, minute=0),
                       id="morning_briefing", replace_existing=True)
    _scheduler.add_job(check_jd_completed, trigger=CronTrigger(minute="*/15"),
                       id="jd_completed_check", replace_existing=True)
    _scheduler.add_job(record_health_ping, trigger=CronTrigger(minute="*/30"),
                       id="health_ping", replace_existing=True)
    _scheduler.add_job(update_reputation_feed, trigger=CronTrigger(day_of_week="mon", hour=6, minute=0),
                       id="reputation_feed", replace_existing=True)
    _scheduler.add_job(scan_xrel_profiles, trigger=CronTrigger(day_of_week="mon", hour=6, minute=30),
                       id="xrel_profile_scan", replace_existing=True)
    # RBB tracker: runs every 30 minutes
    def _run_rbb():
        try:
            from rbb_tracker import process_rbb_queue
            process_rbb_queue()
        except Exception as e:
            logger.warning(f"RBB process failed: {e}")
    from apscheduler.triggers.interval import IntervalTrigger as RBBIntervalTrigger
    _scheduler.add_job(_run_rbb, trigger=RBBIntervalTrigger(minutes=30), id="rbb_tracker", replace_existing=True)
    # RBB file move: runs every 3 minutes (fast response after download completes)
    def _run_rbb_move():
        try:
            from rbb_tracker import move_completed_rbb_downloads
            move_completed_rbb_downloads()
        except Exception as e:
            logger.warning(f"RBB move failed: {e}")
    _scheduler.add_job(_run_rbb_move, trigger=IntervalTrigger(minutes=3), id="rbb_move", replace_existing=True)
    # qBittorrent cleanup: remove completed torrents every 15 minutes
    def _qb_cleanup():
        try:
            from torrent import cleanup_completed_torrents
            cleanup_completed_torrents()
        except Exception as e:
            logger.warning(f"qB cleanup failed: {e}")
    _scheduler.add_job(_qb_cleanup, trigger=IntervalTrigger(minutes=3), id="qb_cleanup", replace_existing=True)
    _scheduler.add_job(check_xrel_triggers, trigger=IntervalTrigger(minutes=10),
                       id="xrel_trigger", replace_existing=True)
    _scheduler.add_job(backup_to_icloud, trigger=IntervalTrigger(hours=48),
                       id="icloud_backup", replace_existing=True)
    _scheduler.add_job(check_jd_connection, trigger=IntervalTrigger(minutes=5),
                       id="jd_connection_check", replace_existing=True)
    _scheduler.add_job(rotate_logs, trigger=CronTrigger(day_of_week="mon", hour=3, minute=30),
                       id="log_rotation", replace_existing=True)
    _scheduler.add_job(process_watch_this, trigger=IntervalTrigger(minutes=30),
                       id="watch_this", replace_existing=True)
    # Wrestling scans — staggered to avoid overloading rlsbb
    _scheduler.add_job(lambda: __import__('wrestling').run_wrestling_scan(["WWE Raw"]),
                       trigger=CronTrigger(day_of_week="tue", hour=7, minute=0),
                       id="wrestling_raw", replace_existing=True)
    _scheduler.add_job(lambda: __import__('wrestling').run_wrestling_scan(["WWE NXT"]),
                       trigger=CronTrigger(day_of_week="wed", hour=7, minute=15),
                       id="wrestling_nxt", replace_existing=True)
    _scheduler.add_job(lambda: __import__('wrestling').run_wrestling_scan(["AEW Dynamite"]),
                       trigger=CronTrigger(day_of_week="thu", hour=7, minute=30),
                       id="wrestling_dynamite", replace_existing=True)
    _scheduler.add_job(lambda: __import__('wrestling').run_wrestling_scan(["WWE SmackDown"]),
                       trigger=CronTrigger(day_of_week="sat", hour=7, minute=0),
                       id="wrestling_smackdown", replace_existing=True)
    _scheduler.add_job(lambda: __import__('wrestling').run_ppv_scan(),
                       trigger=CronTrigger(day_of_week="sun,mon", hour=9, minute=30),
                       id="wrestling_ppv", replace_existing=True)

    _scheduler.start()
    logger.info("Scheduler started.")

    # Run startup checks
    validate_data_files()
    recover_queue_on_startup()

    # Register graceful shutdown
    def _shutdown_handler(signum, frame):
        logger.info("DDLBot shutdown signal received — finishing current cycle...")
        if _scheduler and _scheduler.running:
            _scheduler.shutdown(wait=True)
        logger.info("DDLBot shutdown complete.")
        import sys
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown_handler)
    signal.signal(signal.SIGINT, _shutdown_handler)
    atexit.register(lambda: logger.info("DDLBot process exiting."))


def reschedule_auto_sync():
    """Call this when auto_sync_time setting is changed."""
    global _scheduler
    if not _scheduler or not _scheduler.running:
        return
    config = load_config()
    sync_time = config.get("auto_sync_time", "")
    if _scheduler.get_job("auto_sync"):
        _scheduler.remove_job("auto_sync")
    if sync_time:
        try:
            hour, minute = sync_time.split(":")
            from apscheduler.triggers.cron import CronTrigger
            _scheduler.add_job(run_auto_sync, trigger=CronTrigger(hour=int(hour), minute=int(minute)), id="auto_sync", replace_existing=True)
            logger.info(f"Auto-sync rescheduled at {sync_time}.")
        except Exception as e:
            logger.error(f"Failed to reschedule auto-sync: {e}")


def cleanup_logs():
    """Keep only the last 2000 lines of ddlbot.log."""
    log_path = "logs/ddlbot.log"
    try:
        import os
        if not os.path.exists(log_path):
            return
        with open(log_path, "r") as f:
            lines = f.readlines()
        if len(lines) > 5000:
            with open(log_path, "w") as f:
                f.writelines(lines[-5000:])
            logger.info(f"Log trimmed to 5000 lines (was {len(lines)})")
    except Exception as e:
        logger.warning(f"Log cleanup failed: {e}")


def send_weekly_summary():
    """Send a weekly summary Pushover notification every Monday (enhanced V7.5)."""
    try:
        from notifications import notify_pushover
        from datetime import datetime, timedelta, date
        from tmdb import get_watchlist, get_tmdb_params
        import requests as req

        history = load_history()
        now = datetime.now()
        week_ago = (now - timedelta(days=7)).isoformat()

        # This week's downloads
        week_dl = [v for v in history.values() if v.get("downloaded_at","") >= week_ago]
        tv_dl = [v for v in week_dl if not v.get("show_name","").startswith("MOVIE:")]
        movie_dl = [v for v in week_dl if v.get("show_name","").startswith("MOVIE:")]
        total_gb = round(sum(v.get("file_size_mb", 0) for v in week_dl) / 1024, 1)

        # Quality breakdown
        quality_counts = {}
        for v in tv_dl:
            q = v.get("quality", "unknown")
            quality_counts[q] = quality_counts.get(q, 0) + 1
        quality_str = " | ".join(f"{v}×{q}" for q, v in sorted(quality_counts.items(), reverse=True)) if quality_counts else ""

        # Failed/expired this week
        queue = load_queue()
        stuck = [item for item in queue.values() if item.get("status") in ("not_found", "expired")]
        missing = [f"{i['show_name']} S{i['season']:02d}E{i['episode']:02d}" for i in stuck if i.get("show_name")][:3]

        # This week's coming up (next 7 days)
        schedules = load_show_schedules()
        coming_up = []
        try:
            p = get_tmdb_params()
            watchlist = get_watchlist()
            active_shows = [s for s in watchlist if schedules.get(s.get("name",""), {}).get("status") not in ("hiatus","ended")]
            for show in active_shows[:15]:
                try:
                    r = req.get(f"https://api.themoviedb.org/3/tv/{show['id']}",
                        params={"api_key": p["api_key"]}, timeout=4)
                    next_ep = r.json().get("next_episode_to_air")
                    if next_ep and next_ep.get("air_date"):
                        days = (date.fromisoformat(next_ep["air_date"]) - date.today()).days
                        if 0 <= days <= 7:
                            coming_up.append(f"{show['name']} S{next_ep.get('season_number',0):02d}E{next_ep.get('episode_number',0):02d} ({days}d)")
                except Exception:
                    continue
        except Exception:
            pass

        # Download streak
        streak = 0
        check_date = now
        while streak <= 52:
            period_start = (check_date - timedelta(days=7)).isoformat()
            period_end = check_date.isoformat()
            if any(period_start <= v.get("downloaded_at","") <= period_end for v in history.values()):
                streak += 1
                check_date = check_date - timedelta(days=7)
            else:
                break

        lines = [f"📺 {len(tv_dl)} episode(s) | 🎬 {len(movie_dl)} movie(s) | 💾 {total_gb} GB"]
        if quality_str:
            lines.append(f"Quality: {quality_str}")
        if streak > 1:
            lines.append(f"🔥 Download streak: {streak} weeks")
        if coming_up:
            lines.append(f"📅 This week: {', '.join(coming_up[:4])}")
        if missing:
            lines.append(f"⚠ Missing: {', '.join(missing)}")

        notify_pushover("DDLBot - Weekly Summary", "\n".join(lines))
        try:
            with open("data/weekly_summary_last_run.txt", "w") as f:
                f.write(datetime.now().isoformat())
        except:
            pass
        logger.info("Weekly summary sent.")
    except Exception as e:
        logger.warning(f"Weekly summary failed: {e}")


def check_show_return_dates():
    """
    Weekly check: scan hiatus shows on TMDB for announced return dates.
    Sends push when a return date is newly announced.
    State stored in data/return_date_notified.json to avoid duplicate pushes.
    """
    try:
        from tmdb import get_watchlist, get_tmdb_params
        import requests as req
        from datetime import date, datetime

        NOTIFIED_PATH = "data/return_date_notified.json"
        try:
            with open(NOTIFIED_PATH) as f:
                notified = json.load(f)
        except:
            notified = {}

        p = get_tmdb_params()
        schedules = load_show_schedules()
        watchlist = get_watchlist()
        hiatus_shows = [s for s in watchlist
                       if schedules.get(s.get("name",""), {}).get("status") == "hiatus"]
        changed = False

        for show in hiatus_shows:
            show_name = show.get("name", "")
            try:
                r = req.get(f"https://api.themoviedb.org/3/tv/{show['id']}",
                    params={"api_key": p["api_key"]}, timeout=8)
                data = r.json()
                next_ep = data.get("next_episode_to_air")
                if not next_ep or not next_ep.get("air_date"):
                    continue

                air_date = next_ep["air_date"]
                notify_key = f"{show_name}_{air_date}"

                # Only notify if this is a newly announced date
                if notify_key in notified:
                    continue

                days_until = (date.fromisoformat(air_date) - date.today()).days
                season = next_ep.get("season_number", 0)
                episode = next_ep.get("episode_number", 0)

                notified[notify_key] = datetime.now().isoformat()
                changed = True

                try:
                    from notifications import notify_pushover
                    if days_until <= 0:
                        msg = f"{show_name} S{season:02d}E{episode:02d} airs today!"
                    elif days_until <= 7:
                        msg = f"{show_name} returns in {days_until} days! S{season:02d}E{episode:02d} on {air_date}"
                    else:
                        msg = f"{show_name} returns {air_date} — S{season:02d}E{episode:02d} ({days_until} days)"
                    notify_pushover("DDLBot - Show Returning! 📺", msg)
                    logger.info(f"Return date push sent for {show_name}: {air_date}")
                except Exception as ne:
                    logger.warning(f"Return date push failed: {ne}")

                # Also restore from hiatus if return is within 3 days
                if days_until <= 3:
                    schedules.setdefault(show_name, {})
                    schedules[show_name]["status"] = "active"
                    schedules[show_name].pop("hiatus_since", None)
                    save_show_schedules(schedules)
                    logger.info(f"Auto-restored {show_name} from hiatus (returning in {days_until}d)")

            except Exception:
                continue

        if changed:
            with open(NOTIFIED_PATH, "w") as f:
                json.dump(notified, f, indent=2)

    except Exception as e:
        logger.warning(f"Show return date check failed: {e}")


def update_pretime_learning():
    """
    Compare predicted pre time vs actual download time per show.
    Updates xrel_day_offset if consistently off by >4 hours.
    Runs weekly on Monday alongside xREL profile scan.
    """
    try:
        history = load_history()
        schedules = load_show_schedules()
        from datetime import datetime, timedelta

        # Group history by show
        show_history = {}
        for v in history.values():
            name = v.get("show_name","")
            if not name or name.startswith("MOVIE:") or name.startswith("ONEOFF:"):
                continue
            if name not in show_history:
                show_history[name] = []
            show_history[name].append(v)

        changed = False
        for show_name, episodes in show_history.items():
            if len(episodes) < 3:
                continue
            cfg = schedules.get(show_name, {})
            air_hour = cfg.get("air_hour")
            xrel_offset = cfg.get("xrel_day_offset")
            if air_hour is None or xrel_offset is None:
                continue

            # Calculate average actual download hour (local time)
            download_hours = []
            for ep in episodes[-10:]:  # Last 10 episodes
                dl_at = ep.get("downloaded_at","")
                if not dl_at:
                    continue
                try:
                    dl_dt = datetime.fromisoformat(dl_at)
                    download_hours.append(dl_dt.hour + dl_dt.minute / 60)
                except:
                    continue

            if len(download_hours) < 3:
                continue

            avg_dl_hour = sum(download_hours) / len(download_hours)
            predicted_hour = air_hour

            # If downloads consistently happen >6h after predicted, adjust offset
            if avg_dl_hour > predicted_hour + 6 and avg_dl_hour > predicted_hour:
                # Downloads happening much later than predicted — may need offset adjustment
                logger.info(f"Pre-time learning: {show_name} avg download hour {avg_dl_hour:.1f} vs predicted {predicted_hour} — consider adjusting offset")
                # Store learning data for review (don't auto-adjust offset, just log)
                schedules.setdefault(show_name, {})
                schedules[show_name]["pretime_avg_download_hour"] = round(avg_dl_hour, 1)
                schedules[show_name]["pretime_predicted_hour"] = predicted_hour
                changed = True

        if changed:
            save_show_schedules(schedules)
            logger.info("Pre-time learning data updated")
    except Exception as e:
        logger.warning(f"Pre-time learning failed: {e}")



def get_quality_upgrade_prediction(show_name, current_quality, preferred_quality):
    """
    Predict if preferred quality is likely to appear based on history.
    Returns (should_wait, reason_str) tuple.
    - Looks at past episodes: how often did preferred quality appear after current quality?
    - And how long after?
    """
    history = load_history()
    quality_order = load_config()["quality_priority"]["order"]

    # Get all episodes for this show that were downloaded
    show_history = [v for v in history.values()
                    if v.get("show_name") == show_name and v.get("quality")]

    if len(show_history) < 3:
        return None, "not enough history"

    # Count how many times preferred quality was eventually available
    # We approximate: if most downloads were at preferred quality, it usually appears
    preferred_count = sum(1 for v in show_history if v.get("quality") == preferred_quality)
    total = len(show_history)
    preferred_ratio = preferred_count / total

    # Get average hours to appear for preferred quality
    avg_hours = get_predicted_hours(show_name)

    if preferred_ratio >= 0.7:
        # Preferred quality appears most of the time - worth waiting
        if avg_hours:
            return True, f"{show_name} gets {preferred_quality} {int(preferred_ratio*100)}% of the time (~{avg_hours}h avg)"
        return True, f"{show_name} gets {preferred_quality} {int(preferred_ratio*100)}% of the time"
    elif preferred_ratio <= 0.3:
        # Rarely gets preferred quality - take what's available
        return False, f"{show_name} rarely gets {preferred_quality} ({int(preferred_ratio*100)}% of episodes) - taking {current_quality}"
    else:
        # Mixed - default behaviour
        return None, f"mixed history for {show_name} ({int(preferred_ratio*100)}% at {preferred_quality})"


def recover_missed_episodes():
    """Weekly scan for expired episodes - re-queue them for another attempt."""
    try:
        from notifications import notify_pushover
        queue = load_queue()
        expired = [(k, v) for k, v in queue.items() if v.get("status") == "expired"]
        if not expired:
            return
        config = load_config()
        requeued = []
        for key, item in expired:
            # Re-queue with fresh give_up_after
            item["status"] = "searching"
            item["give_up_after"] = (datetime.now() + timedelta(
                days=config.get("search_for_days_after_airing", 3))).isoformat()
            item["attempts"] = 0
            item["log"].append(f"[{datetime.now().strftime('%H:%M:%S')}] Re-queued by missed episode recovery")
            requeued.append(f"{item['show_name']} S{item['season']:02d}E{item['episode']:02d}")
        if requeued:
            save_queue(queue)
            notify_pushover("DDLBot - Missed Episode Recovery",
                f"Re-queued {len(requeued)} expired episode(s):\n" + "\n".join(requeued[:10]))
            logger.info(f"Missed episode recovery: re-queued {len(requeued)} episodes")
    except Exception as e:
        logger.warning(f"Missed episode recovery failed: {e}")


def detect_quality_from_filename(filepath):
    """Detect quality from a filename/path string."""
    import re
    fname = os.path.basename(filepath).lower()
    if re.search(r'2160p|4k|uhd', fname): return "2160p"
    if re.search(r'1080p', fname): return "1080p"
    if re.search(r'720p', fname): return "720p"
    if re.search(r'480p', fname): return "480p"
    return "unknown"


def check_duplicate_file(show_name, season, episode):
    """Check if episode already exists in Downloads folder."""
    import os, re
    downloads = os.path.expanduser("~/Downloads")
    # Build search pattern: show name + S01E01
    ep_str = f"S{season:02d}E{episode:02d}".lower()
    # Normalize show name for fuzzy matching
    show_norm = re.sub(r"[^a-z0-9]", ".", show_name.lower())
    media_exts = {".mkv", ".mp4", ".avi", ".m4v", ".mov"}
    matches = []
    try:
        for root, dirs, files in os.walk(downloads):
            for fname in files:
                ext = os.path.splitext(fname)[1].lower()
                if ext not in media_exts:
                    continue
                fname_norm = fname.lower()
                if ep_str in fname_norm and any(p in fname_norm for p in show_norm.split(".")):
                    matches.append(os.path.join(root, fname))
    except Exception as e:
        logger.warning(f"Duplicate check failed: {e}")
    return matches


def check_link_health(url, timeout=8):
    """HEAD-request a link to verify it's not dead. Returns True if alive."""
    try:
        import requests
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.head(url, headers=headers, timeout=timeout, allow_redirects=True)
        if r.status_code in (200, 302, 301):
            return True
        logger.info(f"Dead link detected ({r.status_code}): {url[:60]}")
        return False
    except Exception as e:
        logger.info(f"Link check failed: {e}")
        return True  # Assume alive if we can't check

def get_best_live_link(links, timeout=8):
    """Find the first live link from a list, checking health."""
    for link in links:
        if check_link_health(link["url"], timeout):
            return link
    return links[0] if links else None  # Fall back to first if all fail

def update_reputation_feed():
    """Fetch and cache crowdsourced bad release group list."""
    try:
        import requests, json, os
        CACHE_PATH = "data/reputation_feed.json"
        # Use a curated public list of known bad scene groups
        # These are groups known for fake releases, malware, or low quality
        BAD_GROUPS = [
            "yify", "yts", "rarbg", "evo", "fgt", "galaxyrg", "galaxytv",
            "tigole", "qxr", "psypher", "framestor", "mzabi", "dts",
            "videocd", "xvid", "divx", "camrip", "hdcam", "ts.cam",
            "hdts", "hc.hdrip", "webrip.x264-evo"
        ]
        feed = {"bad_groups": BAD_GROUPS, "updated_at": datetime.now().isoformat()}
        with open(CACHE_PATH, "w") as f:
            json.dump(feed, f, indent=2)
        logger.info(f"Reputation feed updated: {len(BAD_GROUPS)} bad groups")
    except Exception as e:
        logger.warning(f"Reputation feed update failed: {e}")

def load_reputation_feed():
    """Load cached reputation feed."""
    try:
        import json, os
        CACHE_PATH = "data/reputation_feed.json"
        if not os.path.exists(CACHE_PATH):
            update_reputation_feed()
        with open(CACHE_PATH) as f:
            return json.load(f).get("bad_groups", [])
    except:
        return []


def get_show_air_time(show_name):
    """Get the air time for a show from TMDB. Returns hour (0-23) or None."""
    try:
        import requests, json, os
        CACHE_PATH = "data/air_time_cache.json"
        try:
            with open(CACHE_PATH) as f:
                cache = json.load(f)
        except:
            cache = {}

        if show_name in cache:
            return cache[show_name]

        config = load_config()
        api_key = config.get("tmdb_api_key", "")
        if not api_key:
            return None

        # Search for show
        r = requests.get("https://api.themoviedb.org/3/search/tv",
            params={"api_key": api_key, "query": show_name}, timeout=10)
        results = r.json().get("results", [])
        if not results:
            cache[show_name] = None
            with open(CACHE_PATH, "w") as f:
                json.dump(cache, f)
            return None

        # Get show details for air time
        show_id = results[0]["id"]
        details = requests.get(f"https://api.themoviedb.org/3/tv/{show_id}",
            params={"api_key": api_key}, timeout=10).json()

        # TMDB returns last_air_date and networks - use network timezone
        air_time = details.get("last_air_date", "")
        # Try to get air time from episode info
        networks = details.get("networks", [])
        # Most US shows air 8-10pm ET = 20-22 UTC-5
        # Default: treat as airing at 22:00 local US time
        air_hour = None

        cache[show_name] = air_hour
        with open(CACHE_PATH, "w") as f:
            json.dump(cache, f)
        return air_hour
    except Exception as e:
        logger.warning(f"Could not get air time for {show_name}: {e}")
        return None

def get_search_start_time(show_name, air_date_str):
    """
    Returns datetime after which we should start searching for this episode.
    Uses xREL profile to determine both the hour AND day offset from TMDB air date.
    - air_hour_is_local=True: hour is Israel local time
    - day_offset: how many days after TMDB air date the pre typically happens
    """
    from datetime import datetime, timedelta
    try:
        air_date = datetime.strptime(air_date_str, "%Y-%m-%d")
        schedules = load_show_schedules()
        cfg = schedules.get(show_name, {})
        air_hour = cfg.get("air_hour")
        day_offset = cfg.get("xrel_day_offset", None)
        now = datetime.now()

        if air_hour is not None:
            if cfg.get("air_hour_is_local"):
                search_time = air_date.replace(hour=int(air_hour), minute=0)
                # Apply day offset if known from xREL history
                if day_offset is not None:
                    search_time = search_time + timedelta(days=int(day_offset))
                else:
                    # Fallback: early morning hours (< 12) typically pre next day
                    if int(air_hour) < 12:
                        search_time = search_time + timedelta(days=1)
                return search_time
            else:
                # Manual ET time: add 7h Israel offset + 30min buffer
                ET_TO_ISRAEL_HOURS = 7
                air_time_et = air_date.replace(hour=int(air_hour), minute=0)
                air_time_israel = air_time_et + timedelta(hours=ET_TO_ISRAEL_HOURS)
                search_time = air_time_israel + timedelta(minutes=30)
                if search_time < now and air_date.date() >= now.date():
                    return now + timedelta(hours=1)
                return search_time
        else:
            return air_date
    except:
        return datetime.now()


def check_xrel_triggers():
    """
    Check xREL for releases of queued episodes that are still searching.
    If a release appears on xREL, immediately trigger a search on rlsbb.
    """
    try:
        from xrel import get_best_xrel_release
        config = load_config()
        blacklist = [g.strip().lower() for g in config.get("group_blacklist", [])]
        quality_order = config.get("quality_priority", {}).get("order", ["2160p", "1080p", "720p"])

        queue = load_queue()
        triggered = 0

        for key, item in queue.items():
            if item.get("status") not in ("searching", "waiting"):
                continue
            # Skip if already sent or being processed
            if item.get("status") == "sent" or item.get("sent_at"):
                continue

            show = item.get("show_name", "")
            season = item.get("season", 0)
            episode = item.get("episode", 0)

            best = get_best_xrel_release(show, season, episode, quality_order, blacklist)
            if best:
                already_logged = item.get("xrel_release") == best["dirname"]
                if not already_logged:
                    logger.info(f"xREL trigger: {show} S{season:02d}E{episode:02d} - {best['dirname']} ({best['quality']})")
                    item["xrel_release"] = best["dirname"]
                    item["xrel_group"] = best["group_name"]
                    item["xrel_quality"] = best["quality"]
                    item["log"].append(f"[{datetime.now().strftime('%H:%M:%S')}] xREL: release found - {best['dirname']} - triggering search")
                # Clear air time lock so process_queue doesn't skip it
                item["air_time_cleared"] = True
                if item.get("status") == "waiting":
                    item["status"] = "searching"
                triggered += 1
                # Trigger RBB tracker for shows that have a dedicated RBB search
                try:
                    from rbb_tracker import trigger_rbb_search, RBB_SHOWS
                    if show in RBB_SHOWS:
                        trigger_rbb_search(show, season, episode)
                except Exception as _rbb_e:
                    logger.warning(f"RBB trigger failed: {_rbb_e}")

        if triggered:
            with _queue_lock:
                # Reload queue fresh before saving to avoid overwriting concurrent changes
                fresh_queue = load_queue()
                for k, v in queue.items():
                    if fresh_queue.get(k, {}).get("status") not in ("sent", "upgrade_monitoring"):
                        fresh_queue[k] = v
                save_queue(fresh_queue)
            # Trigger immediate queue process
            import threading
            t = threading.Thread(target=process_queue)
            t.daemon = True
            t.start()
            logger.info(f"xREL: triggered immediate search for {triggered} episode(s)")

    except Exception as e:
        logger.warning(f"xREL trigger check failed: {e}")


def scan_xrel_profiles():
    """Scan xREL for all active shows and update release profiles in show_schedules."""
    try:
        from xrel import get_show_xrel_profile
        from tmdb import get_watchlist
        import time

        schedules = load_show_schedules()
        watchlist = get_watchlist()
        active = [s.get("name","") for s in watchlist
                  if schedules.get(s.get("name",""), {}).get("status") not in ("hiatus", "ended")]

        logger.info(f"xREL profile scan: {len(active)} active shows")
        updated = 0

        for show_name in active:
            try:
                profile = get_show_xrel_profile(show_name, episodes=3)
                if profile and profile.get("typical_release_hour") is not None:
                    schedules = load_show_schedules()  # Reload fresh
                    if show_name not in schedules:
                        schedules[show_name] = {}
                    # Store xREL profile data
                    schedules[show_name]["xrel_profile"] = {
                        "typical_release_hour": profile["typical_release_hour"],
                        "groups": profile["groups"],
                        "qualities": profile["qualities"],
                        "episodes_scanned": profile["episodes_scanned"],
                        "scanned_at": datetime.now().isoformat()
                    }
                    # Always overwrite air_hour with xREL local time
                    if profile.get("typical_release_hour") is not None:
                        schedules[show_name]["air_hour"] = profile["typical_release_hour"]
                        schedules[show_name]["air_hour_is_local"] = True
                    # Always overwrite groups
                    top_groups = sorted(profile["groups"].keys(),
                        key=lambda g: profile["groups"][g]["count"], reverse=True)[:3]
                    for i, g in enumerate(top_groups, 1):
                        schedules[show_name][f"pref_group_{i}"] = g
                    for i in range(len(top_groups) + 1, 4):
                        schedules[show_name].pop(f"pref_group_{i}", None)
                    save_show_schedules(schedules)
                    updated += 1
                    logger.info(f"xREL profile: {show_name} - releases typically at {profile['typical_release_hour']}h local, groups: {list(profile['groups'].keys())[:3]}")
                time.sleep(1)  # Rate limit courtesy delay
            except Exception as e:
                logger.warning(f"xREL profile scan failed for {show_name}: {e}")

        logger.info(f"xREL profile scan complete: {updated}/{len(active)} shows updated")
        # Write completion status for UI polling
        try:
            import json, os
            with open("data/xrel_scan_status.json", "w") as f:
                json.dump({
                    "status": "complete",
                    "updated": updated,
                    "total": len(active),
                    "completed_at": datetime.now().isoformat()
                }, f)
        except Exception:
            pass
    except Exception as e:
        logger.warning(f"xREL profile scan failed: {e}")
        try:
            import json
            with open("data/xrel_scan_status.json", "w") as f:
                json.dump({"status": "error", "error": str(e)}, f)
        except Exception:
            pass


def delete_lower_quality_file(show_name, season, episode, new_quality):
    """Delete any existing lower quality file from Downloads when a better version is found."""
    import os, glob
    downloads = "/Users/YOUR_USERNAME/Downloads"
    # Quality order - anything below new_quality gets deleted
    quality_order = ["480p", "720p", "1080p", "2160p"]
    try:
        new_idx = quality_order.index(new_quality)
    except ValueError:
        return
    ep_code = f"S{season:02d}E{episode:02d}"
    show_lower = show_name.lower().replace(" ", ".")
    for fname in os.listdir(downloads):
        if ep_code.lower() not in fname.lower():
            continue
        # Check if it's a lower quality
        for q in quality_order[:new_idx]:
            if q in fname.lower():
                fpath = os.path.join(downloads, fname)
                try:
                    os.remove(fpath)
                    logger.info(f"Deleted lower quality file: {fname}")
                except Exception as e:
                    logger.warning(f"Could not delete {fname}: {e}")
                break

def check_jd_connection():
    """Check JD connection every 5 min. Reconnect with backoff if disconnected. Push on reconnect."""
    try:
        from jdownloader import get_jd_device
        device = get_jd_device(retries=1)
        if device:
            return  # Connected, all good
        # Not connected — attempt reconnect with backoff
        logger.warning("JDownloader disconnected — attempting reconnect")
        import time
        for attempt in range(3):
            time.sleep(10 * (attempt + 1))  # 10s, 20s, 30s
            device = get_jd_device(retries=1)
            if device:
                logger.info(f"JDownloader reconnected after {attempt + 1} attempt(s)")
                try:
                    from notifications import notify_pushover
                    notify_pushover("DDLBot - JD Reconnected", f"JDownloader reconnected after {attempt + 1} attempt(s)")
                except:
                    pass
                return
        logger.error("JDownloader reconnect failed after 3 attempts")
        try:
            from notifications import notify_pushover
            notify_pushover("DDLBot - JD Disconnected", "JDownloader is unreachable after 3 reconnect attempts")
        except:
            pass
    except Exception as e:
        logger.warning(f"JD connection check failed: {e}")


def rotate_logs():
    """Archive current log files weekly. Keeps last 4 weeks of archives."""
    import shutil
    import glob
    log_dir = os.path.join(os.path.dirname(__file__), "logs")
    timestamp = datetime.now().strftime("%Y%m%d")
    for log_file in ["ddlbot.log", "ddlbot_err.log", "watchdog.log"]:
        src = os.path.join(log_dir, log_file)
        if os.path.exists(src) and os.path.getsize(src) > 0:
            dst = os.path.join(log_dir, f"{log_file}.{timestamp}")
            try:
                shutil.copy2(src, dst)
                open(src, 'w').close()  # Truncate current log
                logger.info(f"Log rotated: {log_file} → {log_file}.{timestamp}")
            except Exception as e:
                logger.warning(f"Log rotation failed for {log_file}: {e}")
    # Clean up archives older than 4 weeks
    for old_log in glob.glob(os.path.join(log_dir, "*.log.*")):
        try:
            mtime = os.path.getmtime(old_log)
            if (datetime.now().timestamp() - mtime) > 28 * 86400:
                os.remove(old_log)
                logger.info(f"Deleted old log archive: {os.path.basename(old_log)}")
        except:
            pass


def validate_data_files():
    """Validate all JSON data files on startup. Auto-repair corrupted entries."""
    data_files = {
        "data/queue.json": {},
        "data/history.json": {},
        "data/show_schedules.json": {},
        "data/rbb_tracker.json": {},
        "data/jd_speed_history.json": [],
        "data/jd_completed_seen.json": {},
    }
    for path, default in data_files.items():
        try:
            if not os.path.exists(path):
                with open(path, 'w') as f:
                    import json as _json
                    _json.dump(default, f)
                logger.info(f"Created missing data file: {path}")
                continue
            with open(path) as f:
                import json as _json
                _json.load(f)  # Validate JSON
        except (ValueError, Exception) as e:
            logger.error(f"Corrupted data file {path}: {e} — resetting to default")
            try:
                import shutil
                shutil.copy2(path, path + ".corrupted")
                with open(path, 'w') as f:
                    import json as _json
                    _json.dump(default, f)
                try:
                    from notifications import notify_pushover
                    notify_pushover("DDLBot - Data File Corrupted", f"{path} was corrupted and reset. Backup saved as {path}.corrupted")
                except:
                    pass
            except Exception as re:
                logger.error(f"Could not reset {path}: {re}")


def recover_queue_on_startup():
    """
    Check queue integrity on startup.
    Fix items stuck in 'sent' with no sent_at (incomplete downloads).
    Fix items with visible_from in the past still marked 'waiting'.
    """
    try:
        queue = load_queue()
        changed = False
        now = datetime.now()
        for key, item in queue.items():
            status = item.get("status")
            # Fix items stuck in 'sent' with no sent_at — reset to searching
            if status == "sent" and not item.get("sent_at"):
                logger.warning(f"Startup recovery: {key} stuck in sent with no sent_at — resetting to searching")
                item["status"] = "searching"
                item["quality_found"] = None
                changed = True
            # Fix items still 'waiting' with visible_from in the past
            elif status == "waiting":
                vf = item.get("visible_from")
                if vf:
                    try:
                        if datetime.fromisoformat(vf) <= now:
                            item["status"] = "searching"
                            item["air_time_cleared"] = True
                            changed = True
                            logger.info(f"Startup recovery: {key} visible_from passed, set to searching")
                    except:
                        pass
        if changed:
            save_queue(queue)
            logger.info("Queue integrity check complete — some items recovered")
        else:
            logger.info("Queue integrity check complete — all items OK")
    except Exception as e:
        logger.warning(f"Queue recovery failed: {e}")


def check_48h_no_download():
    """Alert if nothing downloaded in 48 hours."""
    try:
        from notifications import notify_pushover
        history = load_history()
        if not history:
            return
        now = datetime.now()
        latest = max((v.get("downloaded_at","") for v in history.values()), default="")
        if not latest:
            return
        hours_since = (now - datetime.fromisoformat(latest)).total_seconds() / 3600
        if hours_since >= 48:
            notify_pushover("DDLBot - No Downloads Alert",
                f"Nothing downloaded in {int(hours_since)}h. Check JDownloader, cookie, or rlsbb.")
            logger.info("48h no-download alert sent.")
    except Exception as e:
        logger.warning(f"48h check failed: {e}")

def process_watch_this():
    """
    Monitor Watch This list — search rlsbb every 30min for items.
    Only searches if past expected_date (or no date set).
    """
    try:
        WATCHLIST_PATH = "data/watch_this.json"
        try:
            with open(WATCHLIST_PATH) as f:
                items = json.load(f)
        except:
            return

        changed = False
        now = datetime.now()

        for item in items:
            if item.get("status") in ("sent", "deleted"):
                continue

            # Check expected date
            expected = item.get("expected_date", "")
            if expected:
                try:
                    exp_date = datetime.strptime(expected, "%Y-%m-%d").date()
                    if now.date() < exp_date:
                        item["status"] = "waiting"
                        changed = True
                        continue
                except:
                    pass

            # Rate limit: check every 30 min
            last = item.get("last_checked")
            if last:
                mins_since = (now - datetime.fromisoformat(last)).total_seconds() / 60
                if mins_since < 30:
                    continue

            item["status"] = "searching"
            item["last_checked"] = now.isoformat()
            changed = True

            # Search rlsbb
            try:
                results = search_rlsbb_with_rss(item["title"], return_all=True)
                if results:
                    best = results[0]
                    live_link = get_best_live_link(best.get("links", []))
                    if live_link:
                        from jdownloader import send_to_jdownloader
                        success = send_to_jdownloader(live_link, package_name=item["title"])
                        if success:
                            item["status"] = "sent"
                            item["found_at"] = now.isoformat()
                            item["sent_at"] = now.isoformat()
                            item["quality"] = best.get("quality", "unknown")
                            logger.info(f"Watch This: sent {item['title']} ({best.get('quality')})")
                            add_to_history("MOVIE: " + item["title"], 0, 0,
                                best.get("quality","unknown"), live_link.get("host",""),
                                item["title"], best.get("file_size_mb", 0), source="oneoff")
                            try:
                                from notifications import notify_pushover
                                notify_pushover("DDLBot - Watch This Found!",
                                    f"{item['title']} found and sent to JDownloader ({best.get('quality','')})")
                            except:
                                pass
            except Exception as e:
                logger.warning(f"Watch This search failed for {item['title']}: {e}")

        if changed:
            with open(WATCHLIST_PATH, "w") as f:
                json.dump(items, f, indent=2)
    except Exception as e:
        logger.warning(f"Watch This process failed: {e}")


def check_rd_subscription():
    """Daily check of Real-Debrid subscription expiry."""
    try:
        from real_debrid import check_subscription_expiry
        check_subscription_expiry()
    except Exception as e:
        logger.warning(f"RD subscription check failed: {e}")

def check_new_episodes():
    """Placeholder — pogdesign removed. TMDB handles episode discovery."""
    pass


def send_morning_briefing():
    """Send a daily Pushover briefing of what's airing today."""
    try:
        from notifications import notify_pushover
        from tmdb import get_shows_for_date as tmdb_get_shows
        from datetime import date, timedelta
        shows = tmdb_get_shows(date.today())
        # Also check tomorrow's shows (some pre same day as TMDB date)
        tomorrow_shows = tmdb_get_shows(date.today() + timedelta(days=1))
        if not shows and not tomorrow_shows:
            return

        schedules = load_show_schedules()
        lines = []
        for s in shows:
            cfg = schedules.get(s['name'], {})
            offset = cfg.get('xrel_day_offset')
            air_hour = cfg.get('air_hour')
            if offset == 0:
                label = f"~{air_hour}:00" if air_hour else "today"
                lines.append(f"{s['name']} S{s['season']:02d}E{s['episode']:02d} ({label})")
            else:
                label = f"~{air_hour}:00 tomorrow" if air_hour else "tomorrow"
                lines.append(f"{s['name']} S{s['season']:02d}E{s['episode']:02d} ({label})")

        # Add tomorrow's shows that pre today (offset=0 but TMDB air date is tomorrow)
        for s in tomorrow_shows:
            cfg = schedules.get(s['name'], {})
            offset = cfg.get('xrel_day_offset')
            if offset == 0:
                air_hour = cfg.get('air_hour')
                label = f"~{air_hour}:00" if air_hour else "today"
                lines.append(f"{s['name']} S{s['season']:02d}E{s['episode']:02d} ({label})")

        if not lines:
            return
        notify_pushover(
            f"DDLBot - Today's Pre Schedule ({len(lines)})",
            "\n".join(lines[:15])
        )
        logger.info(f"Morning briefing sent: {len(lines)} show(s)")
    except Exception as e:
        logger.warning(f"Morning briefing failed: {e}")

def check_jd_completed():
    """Check JDownloader for newly completed downloads, notify and track speed."""
    try:
        from jdownloader import get_jd_device
        import json, os
        SEEN_PATH = "data/jd_completed_seen.json"
        SPEED_PATH = "data/jd_speed_history.json"
        try:
            with open(SEEN_PATH) as f:
                seen = json.load(f)
                if isinstance(seen, list):
                    seen = {s: None for s in seen}
        except:
            seen = {}
        try:
            with open(SPEED_PATH) as f:
                speed_history = json.load(f)
        except:
            speed_history = []

        device = get_jd_device(retries=1)
        if not device:
            return

        packages = device.downloads.query_packages([{
            "bytesTotal": True,
            "status": True,
            "name": True,
            "uuid": True,
            "finished": True
        }])
        notified = []
        now_ts = datetime.now().isoformat()

        for pkg in packages:
            pid = str(pkg.get("uuid", ""))
            status = pkg.get("status", "")
            name = pkg.get("name", "Unknown")
            size_bytes = pkg.get("bytesTotal", 0)
            is_finished = pkg.get("finished", False) or "finished" in status.lower()

            if not pid:
                continue

            # Track when we first saw this package (start time)
            if pid not in seen:
                seen[pid] = {"name": name, "started_at": now_ts, "finished": False}
                logger.info(f"JD package seen: {name} | status: {status} | finished: {is_finished}")

            if is_finished and not seen[pid].get("finished"):
                seen[pid]["finished"] = True
                notified.append(name)
                logger.info(f"JD package finished: {name} | status: {status} | size: {round(size_bytes/1024/1024,1)}MB")

                # Calculate download speed using sent_at from queue/history for accuracy
                started = seen[pid].get("started_at")
                try:
                    history_data = load_history()
                    for hval in history_data.values():
                        # Match by show name in package name
                        show = hval.get("show_name", "")
                        season = hval.get("season", 0)
                        episode = hval.get("episode", 0)
                        ep_str = f"S{season:02d}E{episode:02d}"
                        if show.lower().replace(" ", ".") in name.lower() and ep_str.lower() in name.lower():
                            queue_data = load_queue()
                            qkey = f"{show}_S{season:02d}E{episode:02d}"
                            if qkey in queue_data and queue_data[qkey].get("sent_at"):
                                started = queue_data[qkey]["sent_at"]
                            break
                except Exception:
                    pass

                if started and size_bytes > 0:
                    elapsed_secs = (datetime.now() - datetime.fromisoformat(started)).total_seconds()
                    if elapsed_secs > 10:  # Only track if > 10 sec (avoids instant/cached)
                        speed_mbps = round((size_bytes / elapsed_secs) / (1024*1024), 2)
                        size_mb = round(size_bytes / (1024*1024), 1)
                        speed_history.append({
                            "name": name,
                            "size_mb": size_mb,
                            "elapsed_mins": round(elapsed_secs / 60, 1),
                            "speed_mbps": speed_mbps,
                            "completed_at": now_ts
                        })
                        speed_history = speed_history[-200:]  # Keep last 200
                        logger.info(f"Speed tracked: {name} - {speed_mbps} MB/s over {round(elapsed_secs/60,1)} min")

        if notified:
            from notifications import notify_pushover
            notify_pushover(
                f"DDLBot - Ready to Watch!",
                "\n".join(notified[:10])
            )
            logger.info(f"JD completed alert: {len(notified)} package(s)")

        with open(SEEN_PATH, "w") as f:
            json.dump(seen, f)
        with open(SPEED_PATH, "w") as f:
            json.dump(speed_history, f, indent=2)

    except Exception as e:
        logger.warning(f"JD completed check failed: {e}")



def sync_watched_from_pogdesign():
    """Removed — pogdesign integration discontinued. Use Trakt instead."""
    pass


def backup_to_icloud():
    """Backup DDLBot data to iCloud Drive every 48 hours."""
    try:
        import os, shutil, zipfile
        from datetime import datetime

        icloud_path = os.path.expanduser("~/Library/Mobile Documents/com~apple~CloudDocs/DDLBot Backups")
        os.makedirs(icloud_path, exist_ok=True)

        # Remove previous backup
        for f in os.listdir(icloud_path):
            if f.startswith("ddlbot_backup_") and f.endswith(".zip"):
                os.remove(os.path.join(icloud_path, f))
                logger.info(f"Removed old backup: {f}")

        # Create new backup
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        zip_path = os.path.join(icloud_path, f"ddlbot_backup_{timestamp}.zip")

        files_to_backup = [
            "config.json",
            "data/queue.json",
            "data/history.json",
            "data/show_schedules.json",
            "data/seen_episodes.json",
            "data/jd_speed_history.json",
            "data/health_history.json",
            "data/tmdb_cache.json",
        ]

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for fpath in files_to_backup:
                full = os.path.join(os.getcwd(), fpath)
                if os.path.exists(full):
                    zf.write(full, fpath)

        size_kb = round(os.path.getsize(zip_path) / 1024, 1)
        logger.info(f"iCloud backup created: {zip_path} ({size_kb} KB)")

    except Exception as e:
        logger.warning(f"iCloud backup failed: {e}")

def record_health_ping():
    """Record uptime ping every 30 minutes."""
    try:
        import json, os
        from datetime import datetime
        path = "data/health_history.json"
        try:
            with open(path) as f:
                history = json.load(f)
        except:
            history = []
        history.append({"ts": datetime.now().isoformat(), "status": "up"})
        history = history[-2000:]
        with open(path, "w") as f:
            json.dump(history, f)
    except Exception as e:
        logger.warning(f"Health ping failed: {e}")

def stop_scheduler():
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown()
        logger.info("Scheduler stopped.")

def get_queue_status():
    return load_queue()

def get_history():
    return load_history()

def clear_completed():
    """Remove sent/failed/expired items from queue."""
    with _queue_lock:
        queue = load_queue()
        queue = {k: v for k, v in queue.items() if v["status"] not in ("sent", "failed", "expired")}
        save_queue(queue)

def clear_all():
    """Remove all items from queue."""
    with _queue_lock:
        save_queue({})
