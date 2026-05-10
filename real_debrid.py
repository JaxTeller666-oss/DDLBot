"""
Real-Debrid integration for DDLBot.
- Checks rapidgator host status before downloads
- Monitors subscription expiry (push at 7 days and 48 hours)
"""

import requests
import logging
from datetime import datetime, timedelta

logger = logging.getLogger()

RD_API_KEY = "YOUR_REAL_DEBRID_API_KEY"
RD_BASE = "https://api.real-debrid.com/rest/1.0"
HEADERS = {"Authorization": f"Bearer {RD_API_KEY}"}


def rd_get_user():
    """Get Real-Debrid account info including expiry date."""
    try:
        r = requests.get(f"{RD_BASE}/user", headers=HEADERS, timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        logger.warning(f"Real-Debrid user check failed: {e}")
    return None


def rd_get_hosts_status():
    """Get status of all supported hosts."""
    try:
        r = requests.get(f"{RD_BASE}/hosts/status", headers=HEADERS, timeout=10)
        if r.status_code == 200:
            return r.json()
    except Exception as e:
        logger.warning(f"Real-Debrid hosts status check failed: {e}")
    return None


def is_rapidgator_up():
    """
    Check if rapidgator is currently available on Real-Debrid.
    Returns True if up, False if down, None if check failed.
    """
    try:
        status = rd_get_hosts_status()
        if not status:
            return None
        for host, info in status.items():
            if "rapidgator" in host.lower():
                host_status = info.get("status", "")
                supported = info.get("supported", 0)
                if supported == 1 and host_status == "up":
                    return True
                else:
                    logger.info(f"Real-Debrid: rapidgator status={host_status} supported={supported}")
                    return False
        return None  # Not found in list
    except Exception as e:
        logger.warning(f"Real-Debrid rapidgator check failed: {e}")
        return None


def check_subscription_expiry():
    """
    Check Real-Debrid subscription expiry.
    Sends Pushover notification at 7 days and 48 hours before expiry.
    Records notification sent in data/rd_notified.json to avoid duplicates.
    """
    import json, os
    NOTIFIED_PATH = "data/rd_notified.json"

    try:
        user = rd_get_user()
        if not user:
            return

        expiry_str = user.get("expiration", "")
        if not expiry_str:
            return

        # Parse expiry date
        expiry = datetime.fromisoformat(expiry_str.replace("Z", "+00:00")).replace(tzinfo=None)
        now = datetime.now()
        days_left = (expiry - now).total_seconds() / 86400

        logger.info(f"Real-Debrid subscription expires: {expiry.strftime('%Y-%m-%d')} ({days_left:.1f} days)")

        # Load notification state
        try:
            with open(NOTIFIED_PATH) as f:
                notified = json.load(f)
        except:
            notified = {}

        expiry_key = expiry.strftime("%Y-%m-%d")

        def send_expiry_push(label):
            try:
                from notifications import notify_pushover
                notify_pushover(
                    "DDLBot - Real-Debrid Expiring",
                    f"Subscription expires {expiry.strftime('%B %d, %Y')} ({label})"
                )
                logger.info(f"Real-Debrid expiry push sent: {label}")
            except Exception as e:
                logger.warning(f"Real-Debrid expiry push failed: {e}")

        # 7 day warning
        if days_left <= 7 and not notified.get(f"{expiry_key}_7d"):
            send_expiry_push("7 days remaining")
            notified[f"{expiry_key}_7d"] = datetime.now().isoformat()

        # 48 hour warning
        if days_left <= 2 and not notified.get(f"{expiry_key}_48h"):
            send_expiry_push("48 hours remaining")
            notified[f"{expiry_key}_48h"] = datetime.now().isoformat()

        with open(NOTIFIED_PATH, "w") as f:
            json.dump(notified, f, indent=2)

    except Exception as e:
        logger.warning(f"Real-Debrid subscription check failed: {e}")


def get_subscription_info():
    """Return subscription info dict for display in DDLBot UI."""
    try:
        user = rd_get_user()
        if not user:
            return None
        expiry_str = user.get("expiration", "")
        if not expiry_str:
            return None
        expiry = datetime.fromisoformat(expiry_str.replace("Z", "+00:00")).replace(tzinfo=None)
        days_left = (expiry - datetime.now()).total_seconds() / 86400
        return {
            "username": user.get("username", ""),
            "expiry": expiry.strftime("%Y-%m-%d"),
            "days_left": round(days_left, 1),
            "type": user.get("type", "")
        }
    except Exception as e:
        logger.warning(f"Real-Debrid info failed: {e}")
        return None
