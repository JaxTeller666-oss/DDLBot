"""
jackett.py — Jackett/TorrentLeech search integration for DDLBot.

Provides search_jackett() which returns results in the same format
as search_eztv() for seamless integration into the One-Off tab.
"""

import logging
import requests
import json

logger = logging.getLogger(__name__)

CONFIG_PATH = "config.json"

# TV category IDs for Jackett/Torznab
TV_CATEGORIES = "5000,5030,5040"  # TV, TV/SD, TV/HD
MOVIE_CATEGORIES = "2000,2010,2020,2030,2040,2045,2050,2060"  # Movies


def load_jackett_config():
    try:
        with open(CONFIG_PATH) as f:
            cfg = json.load(f)
        return cfg.get("jackett", {})
    except Exception:
        return {}


def is_configured():
    cfg = load_jackett_config()
    return bool(cfg.get("host") and cfg.get("api_key"))


def search_jackett(query, categories=TV_CATEGORIES, limit=20, indexer="torrentleech"):
    """
    Search Jackett indexers.

    indexer: "torrentleech" (fast, private only) or "all" (all configured indexers)
    Returns list of dicts compatible with search_eztv() output.
    """
    cfg = load_jackett_config()
    if not cfg.get("host") or not cfg.get("api_key"):
        logger.warning("Jackett not configured")
        return []

    host = cfg["host"].rstrip("/")
    api_key = cfg["api_key"]

    url = f"{host}/api/v2.0/indexers/{indexer}/results"
    params = {
        "apikey": api_key,
        "Query": query,
        "Categories": categories,
        "Limit": limit
    }

    try:
        resp = requests.get(url, params=params, timeout=90)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        logger.error(f"Jackett search failed: {e}")
        return []

    results = data.get("Results", [])
    if not results:
        logger.info(f"Jackett: no results for '{query}'")
        return []

    from scraper import detect_quality, is_foreign_release

    parsed = []
    for r in results:
        title = r.get("Title", "")
        if not title:
            continue

        # Filter foreign releases
        if is_foreign_release(title):
            continue

        size_bytes = r.get("Size", 0) or 0
        size_mb = round(size_bytes / (1024 * 1024), 1)
        size_gb = round(size_bytes / (1024 ** 3), 2)

        magnet = r.get("MagnetUri", "") or ""
        link = r.get("Link", "") or ""
        seeders = r.get("Seeders", 0) or 0
        leechers = r.get("Peers", 0) or 0
        tracker = r.get("Tracker", "unknown")
        published = r.get("PublishDate", "")

        quality = detect_quality(title)

        parsed.append({
            "title": title,
            "magnet": magnet,
            "link": link,
            "size_mb": size_mb,
            "size_gb": size_gb,
            "seeders": seeders,
            "leechers": leechers,
            "quality": quality,
            "tracker": tracker,
            "published": published,
        })

    # Sort by seeders descending
    parsed.sort(key=lambda x: x["seeders"], reverse=True)

    logger.info(f"Jackett: {len(parsed)} results for '{query}'")
    return parsed
