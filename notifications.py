import subprocess
import logging
import requests

logger = logging.getLogger(__name__)

TVBOT_URL = "http://localhost:8080"  # Used for deeplinks in Pushover notifications

def load_config():
    import json
    with open("config.json") as f:
        return json.load(f)

def notify(show_name, season, episode, quality, host):
    """Fire all enabled notifications when an episode is sent to JDownloader."""
    title = "DDLBot — Episode Downloaded"
    message = f"{show_name} S{season:02d}E{episode:02d} ({quality} via {host})"
    # Deeplink: open DDLBot dashboard (shows queue)
    deeplink = f"{TVBOT_URL}/#queue"
    notify_mac(title, message)
    notify_pushover(title, message, url=deeplink, url_title="Open DDLBot")

def notify_mac(title, message):
    """Send a native macOS notification via osascript."""
    try:
        script = f'display notification "{message}" with title "{title}" sound name "Glass"'
        subprocess.run(["osascript", "-e", script], check=True, timeout=5)
        logger.info(f"Mac notification sent: {message}")
    except Exception as e:
        logger.warning(f"Mac notification failed: {e}")

def notify_pushover(title, message, url=None, url_title=None):
    """Send a Pushover notification if configured."""
    try:
        config = load_config()
        pushover = config.get("pushover", {})
        user_key = pushover.get("user_key", "")
        api_token = pushover.get("api_token", "")
        if not user_key or not api_token:
            return
        # Try to use Tailscale URL for deeplinks (accessible from iPhone)
        try:
            import socket
            hostname = socket.gethostname()
        except:
            hostname = None
        # Use configured base URL or fall back to Tailscale/localhost
        base_url = config.get("ddlbot_base_url", "http://localhost:8080")
        if url and url.startswith("http://localhost"):
            url = url.replace("http://localhost:8080", base_url)

        data = {
            "token": api_token,
            "user": user_key,
            "title": title,
            "message": message,
            "sound": "magic"
        }
        if url:
            data["url"] = url
        if url_title:
            data["url_title"] = url_title

        response = requests.post("https://api.pushover.net/1/messages.json",
            data=data, timeout=10)
        if response.status_code == 200:
            logger.info(f"Pushover notification sent: {message}")
        else:
            logger.warning(f"Pushover failed: {response.status_code} {response.text}")
    except Exception as e:
        logger.warning(f"Pushover notification failed: {e}")
