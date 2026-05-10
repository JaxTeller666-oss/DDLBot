#!/usr/bin/env python3
"""
DDLBot Watchdog — monitors DDLBot process and restarts if dead.
Run as a separate launchctl service: com.YOUR_USERNAME.ddlbot-watchdog
Checks every 60 seconds. Sends Pushover push on restart.
"""

import subprocess
import time
import logging
import sys
import os
import requests
from datetime import datetime

# ── Config ────────────────────────────────────────────────────────────────────
TVBOT_SERVICE = "com.YOUR_USERNAME.ddlbot"
HEALTH_URL = "http://localhost:8080/api/health"
CHECK_INTERVAL = 60       # seconds between checks
RESTART_COOLDOWN = 120    # seconds to wait after restart before checking again
MAX_RESTARTS_PER_HOUR = 5 # give up if crashing too frequently

# Pushover (reads from DDLBot config)
TVBOT_DIR = os.path.expanduser("~/DDLBot")
LOG_PATH = os.path.join(TVBOT_DIR, "logs", "watchdog.log")

# ── Logging ───────────────────────────────────────────────────────────────────
os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
logging.basicConfig(
    handlers=[logging.FileHandler(LOG_PATH), logging.StreamHandler(sys.stdout)],
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger()


def get_pushover_keys():
    """Load Pushover keys from DDLBot config."""
    import json
    try:
        with open(os.path.join(TVBOT_DIR, "config.json")) as f:
            cfg = json.load(f)
        return cfg.get("pushover_token"), cfg.get("pushover_user")
    except:
        return None, None


def send_push(title, message):
    """Send Pushover notification."""
    token, user = get_pushover_keys()
    if not token or not user:
        logger.warning("Pushover keys not found - skipping notification")
        return
    try:
        requests.post("https://api.pushover.net/1/messages.json", data={
            "token": token, "user": user,
            "title": title, "message": message
        }, timeout=10)
    except Exception as e:
        logger.warning(f"Push failed: {e}")


def is_ddlbot_healthy():
    """Check if DDLBot is responding to health checks."""
    try:
        r = requests.get(HEALTH_URL, timeout=10)
        return r.status_code == 200
    except:
        return False


def restart_ddlbot():
    """Restart DDLBot via launchctl."""
    try:
        subprocess.run(["launchctl", "stop", TVBOT_SERVICE], timeout=30)
        time.sleep(3)
        subprocess.run(["launchctl", "start", TVBOT_SERVICE], timeout=30)
        logger.info("DDLBot restarted via launchctl")
        return True
    except Exception as e:
        logger.error(f"Failed to restart DDLBot: {e}")
        return False


def main():
    logger.info("DDLBot Watchdog started")
    restart_times = []

    while True:
        time.sleep(CHECK_INTERVAL)

        if not is_ddlbot_healthy():
            logger.warning("DDLBot health check failed — attempting restart")

            # Check restart frequency
            now = datetime.now().timestamp()
            restart_times = [t for t in restart_times if now - t < 3600]

            if len(restart_times) >= MAX_RESTARTS_PER_HOUR:
                logger.error(f"DDLBot crashed {MAX_RESTARTS_PER_HOUR}+ times in 1 hour — giving up")
                send_push(
                    "DDLBot Watchdog — CRITICAL",
                    f"DDLBot crashed {MAX_RESTARTS_PER_HOUR}+ times in 1 hour. Manual intervention needed."
                )
                break

            if restart_ddlbot():
                restart_times.append(now)
                send_push(
                    "DDLBot Watchdog — Restarted",
                    f"DDLBot was unresponsive and has been restarted. (Restart #{len(restart_times)} this hour)"
                )
                time.sleep(RESTART_COOLDOWN)
            else:
                send_push(
                    "DDLBot Watchdog — Restart Failed",
                    "DDLBot is down and could not be restarted. Manual intervention needed."
                )
        else:
            logger.debug("DDLBot healthy")


if __name__ == "__main__":
    main()
