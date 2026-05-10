import json
import logging

logger = logging.getLogger(__name__)

CONFIG_PATH = "config.json"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)

def get_jd_device(retries=3):
    """Connect to JDownloader via MyJDownloader API and return the device."""
    try:
        import myjdapi
    except ImportError:
        logger.error("myjdapi not installed. Run: pip3 install myjdapi")
        return None

    config = load_config()
    jd_config = config["myjdownloader"]

    for attempt in range(retries):
        try:
            jd = myjdapi.Myjdapi()
            jd.set_app_key("DDLBot")
            jd.connect(jd_config["email"], jd_config["password"])
            jd.update_devices()
            device_name = jd_config.get("device_name", "MY_PC")
            device = jd.get_device(device_name)
            logger.info(f"Connected to JDownloader device: {device_name}")
            return device
        except Exception as e:
            wait = 2 ** attempt * 5  # 5s, 10s, 20s
            logger.warning(f"JDownloader connect attempt {attempt+1}/{retries} failed: {e}. Retrying in {wait}s...")
            if attempt < retries - 1:
                import time
                time.sleep(wait)

    logger.error("Failed to connect to JDownloader after all retries.")
    return None

def send_to_jdownloader(url, package_name="DDLBot Download", show_name=None, episode_info=None):
    """
    Send a single URL to JDownloader.
    Returns True if successful, False if not.
    """
    if show_name and episode_info:
        package_name = f"{show_name} — {episode_info}"

    device = get_jd_device()
    if device is None:
        return False

    try:
        device.linkgrabber.add_links([{
            "autostart": True,
            "links": url,
            "packageName": package_name,
            "overwritePackagizerRules": False
        }])
        logger.info(f"Sent to JDownloader: {package_name} — {url}")
        return True
    except Exception as e:
        logger.error(f"Failed to send link to JDownloader: {e}")
        return False

def send_multiple_to_jdownloader(urls, package_name="DDLBot Download"):
    """
    Send multiple URLs (e.g. multi-part files) to JDownloader as one package.
    Returns True if successful.
    """
    device = get_jd_device()
    if device is None:
        return False

    try:
        combined = "\n".join(urls)
        device.linkgrabber.add_links([{
            "autostart": True,
            "links": combined,
            "packageName": package_name,
            "overwritePackagizerRules": False
        }])
        logger.info(f"Sent {len(urls)} links to JDownloader as package: {package_name}")
        return True
    except Exception as e:
        logger.error(f"Failed to send links to JDownloader: {e}")
        return False

def test_connection():
    """
    Test that JDownloader can be reached. Used by the UI test mode.
    Returns dict with success status and message.
    """
    device = get_jd_device(retries=1)
    if device:
        return {"success": True, "message": "JDownloader connected successfully."}
    else:
        return {
            "success": False,
            "message": "Could not reach JDownloader. Make sure it is open and MyJDownloader is enabled in Settings -> Advanced Settings."
        }
