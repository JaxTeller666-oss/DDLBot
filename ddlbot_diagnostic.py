"""DDLBot Pre-Monday Diagnostic — checks everything needed for LWT autonomous test"""
import json, os, subprocess
from datetime import datetime

try:
    import requests
except ImportError:
    print("Installing requests...")
    subprocess.run(["pip3", "install", "requests", "--break-system-packages", "-q"])
    import requests

BASE = "http://localhost:8080"
TVBOT_DIR = os.path.expanduser("~/DDLBot")
results = []

def check(name, ok, detail=""):
    status = "✅" if ok else "❌"
    results.append((status, name, detail))
    line = f"{status} {name}"
    if detail:
        line += f" — {detail}"
    print(line)

print("\n" + "="*60)
print("DDLBot Pre-Monday Diagnostic")
print(f"Run at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print("="*60 + "\n")

print("── Core Health ──────────────────────────────────────────")
try:
    r = requests.get(f"{BASE}/api/health", timeout=5)
    data = r.json()
    check("DDLBot responding", r.status_code == 200)
    check("JDownloader connected", data.get("jd_connected", False))
    check("Cookie valid", data.get("cookie_valid", False))
    check("Rapidgator up", data.get("rapidgator_up", False))
except Exception as e:
    check("DDLBot responding", False, str(e))
    check("JDownloader connected", False, "DDLBot unreachable")
    check("Cookie valid", False, "DDLBot unreachable")
    check("Rapidgator up", False, "DDLBot unreachable")

print("\n── Queue State ──────────────────────────────────────────")
try:
    r = requests.get(f"{BASE}/api/queue", timeout=5)
    queue = r.json()
    lwt = [v for v in queue.values() if "Last Week Tonight" in v.get("show_name","")]
    marshals = [v for v in queue.values() if "Marshal" in v.get("show_name","")]
    check("LWT in queue", len(lwt) > 0,
          f"status={lwt[0].get('status')} vf={str(lwt[0].get('visible_from','?'))[:16]}" if lwt else "NOT FOUND ⚠️")
    check("Marshals in queue", len(marshals) > 0,
          f"status={marshals[0].get('status')}" if marshals else "NOT FOUND ⚠️")
    stuck = [v for v in queue.values() if v.get("status") in ("sent","upgrade_monitoring")]
    check("No stuck items in queue", len(stuck) == 0,
          f"{len(stuck)} stuck: {', '.join(v.get('show_name','?') for v in stuck[:3])}" if stuck else "")
    total = len(queue)
    check("Queue not empty", total > 0, f"{total} items total")
except Exception as e:
    check("Queue accessible", False, str(e))

print("\n── LWT Show Config ──────────────────────────────────────")
try:
    r = requests.get(f"{BASE}/api/show-config/Last Week Tonight with John Oliver", timeout=5)
    cfg = r.json()
    check("LWT xrel_day_offset set", cfg.get("xrel_day_offset") is not None,
          f"offset={cfg.get('xrel_day_offset')}")
    check("LWT air_hour set", cfg.get("air_hour") is not None,
          f"hour={cfg.get('air_hour')}")
    check("LWT pref_group set", bool(cfg.get("pref_group_1")),
          f"group={cfg.get('pref_group_1','NOT SET ⚠️')}")
    check("LWT quality set", bool(cfg.get("quality")),
          f"quality={cfg.get('quality','NOT SET')}")
except Exception as e:
    check("LWT config accessible", False, str(e))

print("\n── Pogdesign Severed ────────────────────────────────────")
try:
    with open(os.path.join(TVBOT_DIR, "scheduler.py")) as f:
        content = f.read()
    sync_job_present = "add_job(sync_watched_from_pogdesign" in content
    mark_calls = content.count("from pogdesign import mark_episode_watched")
    check("pogdesign sync job removed", not sync_job_present,
          "STILL SCHEDULED ⚠️" if sync_job_present else "")
    check("pogdesign mark_watched removed", mark_calls == 0,
          f"{mark_calls} call(s) remain ⚠️" if mark_calls else "")
except Exception as e:
    check("pogdesign scheduler check", False, str(e))

try:
    r = requests.get(f"{BASE}/api/history", timeout=10)
    history = r.json()
    rogue = [v for v in history.values() if v.get("host") == "pogdesign"]
    check("History clean (no pogdesign)", len(rogue) == 0,
          f"{len(rogue)} rogue entries ⚠️" if rogue else "")
except Exception as e:
    check("History accessible", False, str(e))

print("\n── Data Files ───────────────────────────────────────────")
for fname in ["queue.json", "show_schedules.json", "wrestling_config.json",
              "watch_this.json", "proper_scan.json", "wrestling_scan.json"]:
    path = os.path.join(TVBOT_DIR, "data", fname)
    try:
        with open(path) as f:
            json.load(f)
        check(f"data/{fname}", True)
    except FileNotFoundError:
        check(f"data/{fname}", False, "file missing")
    except Exception as e:
        check(f"data/{fname}", False, f"corrupted: {e}")

print("\n── Background Services ──────────────────────────────────")
try:
    result = subprocess.run(["launchctl", "list", "com.YOUR_USERNAME.ddlbot-watchdog"],
                           capture_output=True, text=True)
    check("Watchdog running", result.returncode == 0)
except Exception as e:
    check("Watchdog running", False, str(e))

try:
    result = subprocess.run(["launchctl", "list", "com.YOUR_USERNAME.ddlbot"],
                           capture_output=True, text=True)
    check("DDLBot launchctl active", result.returncode == 0)
except Exception as e:
    check("DDLBot launchctl active", False, str(e))

try:
    result = subprocess.run(["tailscale", "funnel", "status"],
                           capture_output=True, text=True)
    check("Tailscale Funnel active", "Funnel on" in result.stdout)
except Exception as e:
    check("Tailscale Funnel active", False, str(e))

print("\n" + "="*60)
fails = [r for r in results if r[0] == "❌"]
if not fails:
    print("ALL CLEAR ✅ — DDLBot is ready for Monday's LWT test")
else:
    print(f"{len(fails)} ISSUE(S) NEED ATTENTION ❌")
    for s, n, d in fails:
        print(f"  • {n}" + (f": {d}" if d else ""))
print("="*60)
