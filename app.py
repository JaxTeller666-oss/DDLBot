from flask import Flask, render_template_string, jsonify, request, redirect, make_response
import json
import logging
import os
import secrets as _secrets
from datetime import datetime

root_logger = logging.getLogger()
root_logger.handlers.clear()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)
# Suppress noisy APScheduler logs
logging.getLogger('apscheduler').setLevel(logging.WARNING)
# Use root logger to avoid duplicate entries from multiple modules
logger = logging.getLogger()

app = Flask(__name__)
# Load or generate persistent secret key
_SECRET_KEY_PATH = "data/secret_key.txt"
try:
    with open(_SECRET_KEY_PATH) as _f:
        app.secret_key = _f.read().strip()
except:
    app.secret_key = _secrets.token_hex(32)
    os.makedirs("data", exist_ok=True)
    with open(_SECRET_KEY_PATH, "w") as _f:
        _f.write(app.secret_key)

# Rate limiting: max 120 API requests per minute per IP
import time as _time
import threading as _threading
_rate_limit_lock = _threading.Lock()
_rate_limit_counts = {}  # {ip: [timestamps]}
RATE_LIMIT_MAX = 120
RATE_LIMIT_WINDOW = 60  # seconds

def _check_rate_limit(ip):
    """Returns True if request is allowed, False if rate limited."""
    now = _time.time()
    with _rate_limit_lock:
        timestamps = _rate_limit_counts.get(ip, [])
        # Keep only timestamps within window
        timestamps = [t for t in timestamps if now - t < RATE_LIMIT_WINDOW]
        if len(timestamps) >= RATE_LIMIT_MAX:
            _rate_limit_counts[ip] = timestamps
            return False
        timestamps.append(now)
        _rate_limit_counts[ip] = timestamps
        return True
CONFIG_PATH = "config.json"
DATA_PATH = "data/queue.json"
SHOW_SCHEDULES_PATH = "data/show_schedules.json"

def load_config():
    with open(CONFIG_PATH) as f:
        return json.load(f)

def save_config(config):
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)

def load_queue():
    try:
        with open(DATA_PATH) as f:
            return json.load(f)
    except:
        return {}

def save_queue(queue):
    with open(DATA_PATH, "w") as f:
        json.dump(queue, f, indent=2)

def load_show_schedules():
    try:
        with open(SHOW_SCHEDULES_PATH) as f:
            return json.load(f)
    except:
        return {}

def save_show_schedules(schedules):
    with open(SHOW_SCHEDULES_PATH, "w") as f:
        json.dump(schedules, f, indent=2)

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="DDLBot">
<meta name="theme-color" content="#a78bfa">
<link rel="manifest" href="/static/manifest.json">
<link rel="apple-touch-icon" href="/static/icons/icon-192.png">
<link rel="apple-touch-startup-image" href="/static/icons/splash-1290x2796.png" media="(device-width: 430px) and (device-height: 932px) and (-webkit-device-pixel-ratio: 3)">
<link rel="apple-touch-startup-image" href="/static/icons/splash-1179x2556.png" media="(device-width: 393px) and (device-height: 852px) and (-webkit-device-pixel-ratio: 3)">
<link rel="apple-touch-startup-image" href="/static/icons/splash-1170x2532.png" media="(device-width: 390px) and (device-height: 844px) and (-webkit-device-pixel-ratio: 3)">
<link rel="apple-touch-startup-image" href="/static/icons/splash-1080x2340.png" media="(device-width: 360px) and (device-height: 780px) and (-webkit-device-pixel-ratio: 3)">
<link rel="apple-touch-startup-image" href="/static/icons/splash-828x1792.png" media="(device-width: 414px) and (device-height: 896px) and (-webkit-device-pixel-ratio: 2)">
<link rel="apple-touch-startup-image" href="/static/icons/splash-750x1334.png" media="(device-width: 375px) and (device-height: 667px) and (-webkit-device-pixel-ratio: 2)">
<title>DDLBot</title>
<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#080b14;color:#c8d4e8;background-size:cover;background-position:center;background-attachment:fixed}
.topbar{background:var(--topbar-bg, #0c1120);border-bottom:1px solid var(--border-color, #1e2d4a);padding:18px 28px;display:flex;align-items:center;justify-content:space-between;position:relative}
.topbar h1{font-size:36px;font-weight:800;color:#a78bfa;letter-spacing:-1px;text-shadow:0 0 40px rgba(167,139,250,0.6)}
body.light-mode{background:#f0f0f5;color:#1a1a2e}
body.light-mode .topbar{background:#1a1f3a;border-bottom:1px solid #312e6e}
body.light-mode .card{background:#ffffff;border-color:#e0e0ef}
body.light-mode .stat{background:#ffffff;border-color:#e0e0ef}
body.light-mode .stat .num{color:#6d28d9}
body.light-mode td{color:#1a1a2e;border-bottom-color:#e0e0ef}
body.light-mode th{color:#6d28d9;border-bottom-color:#e0e0ef}
body.light-mode input[type=text],body.light-mode input[type=password],body.light-mode input[type=time],body.light-mode input[type=number],body.light-mode textarea,body.light-mode select{background:#f8f8ff;border-color:#c4b5fd;color:#1a1a2e}
body.light-mode .log-box{background:#f0f0f8;border-color:#c4b5fd;color:#4a4a8a}
body.light-mode .host-pill{background:#ede9fe;color:#5b21b6;border-color:#c4b5fd}
body.light-mode .show-row{border-bottom-color:#e0e0ef}
body.light-mode .empty{color:#8888aa}
body.light-mode .card h2{color:#1a1a2e}
body.light-mode .msgbar.ok{background:#d1fae5;border-color:#6ee7b7;color:#065f46}
body.light-mode [style*="var(--card-bg"]{background:#f8f8ff !important;border-color:#e0e0ef !important}
body.light-mode [style*="var(--text-color"]{color:#1a1a2e !important}
body.light-mode [style*="var(--muted-color"]{color:#6b7280 !important}
body.light-mode #health-panel div{background:#ffffff !important;border-color:#e0e0ef !important;color:#1a1a2e}
body.light-mode .msgbar.err{background:#fee2e2;border-color:#fca5a5;color:#991b1b}
body.light-mode nav a{color:#a78bfa}
body.light-mode nav a.active{background:#312e6e;color:#e9d5ff;border-color:#6d28d9}
nav{display:flex;gap:4px;position:absolute;left:50%;transform:translateX(-50%)}
nav a{color:#5a7099;text-decoration:none;font-size:14px;padding:6px 14px;border-radius:6px;cursor:pointer}
nav a:hover{color:#a78bfa;background:#141c2e}
nav a.active{color:#a78bfa;background:#1a1f3a;border:1px solid #312e6e}
.page{display:none;padding:28px;max-width:960px;margin:0 auto}
.page.active{display:block}
.card{background:#0e1526;border-radius:12px;border:1px solid #1a2540;padding:20px 24px;margin-bottom:16px}
.card h2{font-size:15px;font-weight:600;margin-bottom:16px;color:#e2e8f4}
.stat-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:20px}
.stat{background:#0e1526;border:1px solid #1a2540;border-radius:12px;padding:16px;text-align:center}
.stat .num{font-size:28px;font-weight:700;color:#a78bfa}
.stat .lbl{font-size:12px;color:#4a6080;margin-top:4px}
.badge{display:inline-block;font-size:11px;font-weight:600;padding:3px 9px;border-radius:20px}
.b-sent{background:#0d2e1f;color:#4ade80;border:1px solid #166534}
.b-waiting{background:#2a1f08;color:#fbbf24;border:1px solid #854d0e}
.b-searching{background:#0d1a35;color:#60a5fa;border:1px solid #1e40af}
.b-failed{background:#2a0d0d;color:#f87171;border:1px solid #991b1b}
.b-4k{background:#0d1a35;color:#818cf8;border:1px solid #3730a3}
.b-hdr{background:#1a0d35;color:#c084fc;border:1px solid #6b21a8}
.b-1080{background:#0d2e1f;color:#34d399;border:1px solid #065f46}
.b-720{background:#2a1f08;color:#fbbf24;border:1px solid #92400e}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;font-size:11px;color:#3a5070;font-weight:600;letter-spacing:.06em;text-transform:uppercase;padding:0 8px 12px 0;border-bottom:1px solid #1a2540}
td{padding:13px 8px 13px 0;border-bottom:1px solid #111d30;vertical-align:middle;color:#c8d4e8}
tr:last-child td{border-bottom:none}
button{background:#312e6e;color:#c4b5fd;border:1px solid #4338ca;border-radius:7px;padding:9px 18px;font-size:14px;cursor:pointer;font-weight:700}
button:hover{background:#3d399a}
.btn-outline{background:transparent;color:#5a7099;border:1px solid #1e2d4a}
.btn-outline:hover{background:#0e1526;color:#a78bfa;border-color:#4338ca}
.btn-red{background:#4a0d0d;color:#f87171;border:1px solid #991b1b}
input[type=text],input[type=password],input[type=time],input[type=number]{background:#080b14;border:1px solid #1e2d4a;color:#c8d4e8;border-radius:7px;padding:8px 12px;font-size:14px;width:100%;outline:none}
input:focus{border-color:#4338ca}
input::placeholder{color:#2a3d5a}
.form-row{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}
label{font-size:12px;color:#3a5070;display:block;margin-bottom:4px;font-weight:500}
.search-box{display:flex;gap:10px;margin-bottom:20px}
.search-box input{flex:1}
.result-row{padding:14px 0;border-bottom:1px solid #111d30}
.result-row:last-child{border-bottom:none}
.result-title{font-size:14px;font-weight:500;margin-bottom:6px;color:#e2e8f4}
.result-meta{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.host-pill{background:#111d30;color:#5a7099;font-size:11px;padding:2px 8px;border-radius:20px;border:1px solid #1e2d4a}
.log-box{background:#060910;border:1px solid #1a2540;border-radius:7px;padding:12px;font-size:12px;font-family:monospace;max-height:120px;overflow-y:auto;color:#4a7a4a;margin-top:8px}
.window-row{display:grid;grid-template-columns:1fr 1fr 1fr auto;gap:10px;align-items:end;margin-bottom:10px}
.show-row{display:flex;align-items:center;gap:10px;padding:12px 0;border-bottom:1px solid #111d30}
.show-row:last-child{border-bottom:none}
.accordion-header{display:flex;align-items:center;justify-content:space-between;cursor:pointer;user-select:none}
.accordion-header h2{margin:0}
.accordion-arrow{font-size:16px;color:#a78bfa;transition:transform 0.2s}
.accordion-body{margin-top:16px}
.msgbar.ok{background:#0d2e1f;border:1px solid #166534;color:#4ade80}
.msgbar.err{background:#2a0d0d;border:1px solid #991b1b;color:#f87171}
.empty{text-align:center;padding:40px;color:#2a3d5a;font-size:14px}
.spinner{display:inline-block;width:14px;height:14px;border:2px solid #1e2d4a;border-top-color:#a78bfa;border-radius:50%;animation:spin .7s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
@media (max-width: 768px) {
  .topbar{padding:10px 14px;flex-wrap:wrap;gap:8px}
  .topbar h1{font-size:24px}
  .topbar h1 svg{width:32px;height:32px}
  nav{position:relative !important;left:auto !important;transform:none !important;margin-left:0;width:100%;justify-content:center;flex-wrap:wrap;gap:3px}
  .topbar{flex-wrap:wrap;gap:8px}
  nav a{font-size:12px;padding:5px 10px}
  .page{padding:14px;max-width:100%}
  .stat-grid{grid-template-columns:repeat(2,1fr);gap:8px}
  .stat .num{font-size:22px}
  .card{padding:14px 16px}
  table{font-size:12px}
  th{font-size:10px;padding:0 4px 8px 0}
  td{padding:8px 4px;font-size:12px}
  button{font-size:12px;padding:8px 12px}
  .btn-outline{font-size:12px;padding:8px 12px}
  .window-row{grid-template-columns:1fr 1fr;gap:6px}
  .show-row{flex-wrap:wrap;gap:6px}
  .search-box{flex-wrap:wrap}
  .search-box input{min-width:0}
  .log-box{max-height:80px;font-size:11px}
  #health-panel{flex-direction:column;gap:8px}
  .form-row{grid-template-columns:1fr}
  .accordion-body table{display:block;overflow-x:auto}
}
@media (max-width: 900px) and (orientation: landscape) {
  nav{position:relative !important;left:auto !important;transform:none !important;margin-left:auto;width:auto;flex-wrap:nowrap}
  .topbar{flex-wrap:nowrap;align-items:center}
}
</style>
</head>
<body>
<div class="topbar">
  <h1 style="display:flex;align-items:center;gap:10px;cursor:pointer" onclick="showPage('dashboard')" title="Go to Dashboard">
    <svg width="48" height="48" viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg">
      <rect width="32" height="32" rx="6" fill="#1a1f3a"/>
      <rect x="3" y="6" width="26" height="17" rx="3" fill="#0c1120" stroke="#a78bfa" stroke-width="1.5"/>
      <rect x="6" y="9" width="20" height="11" rx="1.5" fill="#a78bfa" opacity="0.1"/>
      <circle cx="10" cy="14.5" r="2.5" fill="#a78bfa" opacity="0.6"/>
      <line x1="14" y1="12" x2="25" y2="12" stroke="#a78bfa" stroke-width="1" opacity="0.5"/>
      <line x1="14" y1="14.5" x2="25" y2="14.5" stroke="#a78bfa" stroke-width="1" opacity="0.5"/>
      <line x1="14" y1="17" x2="22" y2="17" stroke="#a78bfa" stroke-width="1" opacity="0.5"/>
      <rect x="13" y="23" width="6" height="2.5" rx="1" fill="#312e6e"/>
      <rect x="9" y="25.5" width="14" height="1.5" rx="0.75" fill="#1a1f3a" stroke="#312e6e" stroke-width="0.5"/>
    </svg>
    <span style="display:flex;flex-direction:column;line-height:1.2">
      <span>DDLBot</span>
      <span style="font-size:11px;font-weight:400;color:#a78bfa !important;letter-spacing:0.5px;opacity:1">v8.0</span>
    </span>
    <span style="font-size:13px;font-weight:400;color:#7c6aad;letter-spacing:0.5px;display:flex;align-items:center;gap:6px;margin-left:4px">
      one Bot to download them all
      <svg width="36" height="36" viewBox="0 0 100 110" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0">
        <defs>
          <linearGradient id="gld" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" style="stop-color:#f59e0b"/>
            <stop offset="100%" style="stop-color:#b45309"/>
          </linearGradient>
        </defs>
        <!-- Wrist cuff -->
        <rect x="20" y="72" width="60" height="30" rx="6" fill="url(#gld)"/>
        <line x1="20" y1="82" x2="80" y2="82" stroke="#92400e" stroke-width="1.5"/>
        <!-- Palm plate -->
        <rect x="18" y="44" width="64" height="32" rx="5" fill="url(#gld)"/>
        <!-- Knuckle ridges -->
        <line x1="22" y1="52" x2="78" y2="52" stroke="#92400e" stroke-width="1"/>
        <!-- Fingers (4) with plates -->
        <rect x="22" y="16" width="12" height="32" rx="4" fill="url(#gld)"/>
        <line x1="22" y1="28" x2="34" y2="28" stroke="#92400e" stroke-width="1"/>
        <rect x="36" y="10" width="12" height="36" rx="4" fill="url(#gld)"/>
        <line x1="36" y1="22" x2="48" y2="22" stroke="#92400e" stroke-width="1"/>
        <rect x="50" y="10" width="12" height="36" rx="4" fill="url(#gld)"/>
        <line x1="50" y1="22" x2="62" y2="22" stroke="#92400e" stroke-width="1"/>
        <rect x="64" y="16" width="12" height="32" rx="4" fill="url(#gld)"/>
        <line x1="64" y1="28" x2="76" y2="28" stroke="#92400e" stroke-width="1"/>
        <!-- Thumb -->
        <rect x="4" y="48" width="16" height="10" rx="5" fill="url(#gld)"/>
        <!-- 6 Infinity stones -->
        <circle cx="30" cy="58" r="5" fill="#a78bfa"/>
        <circle cx="42" cy="58" r="5" fill="#60a5fa"/>
        <circle cx="54" cy="58" r="5" fill="#f87171"/>
        <circle cx="66" cy="58" r="5" fill="#4ade80"/>
        <circle cx="36" cy="78" r="4" fill="#fbbf24"/>
        <circle cx="64" cy="78" r="4" fill="#f97316"/>
      </svg>
    </span>
  </h1>
  <nav id="nav">
    <a class="active" data-page="dashboard">Dashboard</a>
    <a data-page="oneoff">One-Off Search</a>

    <a data-page="shows">My Shows</a>
    <a data-page="wrestling">Wrestling</a>
    <a data-page="history">History</a>
    <a data-page="stats">Stats</a>
    <a data-page="hiatus">Hiatus</a>
    <a data-page="settings">Settings</a>
  </nav>
</div>

<div id="page-dashboard" class="page active">
  <div id="msgbar" class="msgbar"></div>
  <div id="health-panel" style="display:flex;gap:6px;flex-wrap:nowrap;margin-bottom:16px;overflow-x:auto">
    <div style="background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;padding:7px 10px;font-size:12px;display:flex;align-items:center;gap:6px;white-space:nowrap">
      <span id="h-jd-dot" style="width:8px;height:8px;border-radius:50%;background:#555;display:inline-block;flex-shrink:0"></span>
      <span>JDownloader: <span id="h-jd-txt" style="font-weight:500">checking...</span></span>
    </div>
    <div style="background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;padding:7px 10px;font-size:12px;display:flex;align-items:center;gap:6px;white-space:nowrap">
      <span id="h-rg-dot" style="width:8px;height:8px;border-radius:50%;background:#555;display:inline-block;flex-shrink:0"></span>
      <span>Rapidgator: <span id="h-rg-txt" style="font-weight:500">checking...</span></span>
    </div>
    <div style="background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;padding:7px 10px;font-size:12px;display:flex;align-items:center;gap:6px;white-space:nowrap">
      <span id="h-userhd-dot" style="width:8px;height:8px;border-radius:50%;background:#555;display:inline-block;flex-shrink:0"></span>
      <span>UserHD: <span id="h-userhd-txt" style="font-weight:500">checking...</span></span>
    </div>
    <div style="background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;padding:7px 10px;font-size:12px;display:flex;align-items:center;gap:6px;white-space:nowrap">
      <span id="h-xrel-dot" style="width:8px;height:8px;border-radius:50%;background:#555;display:inline-block;flex-shrink:0"></span>
      <span>xREL: <span id="h-xrel-txt" style="font-weight:500">checking...</span></span>
    </div>
    <div style="background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;padding:7px 10px;font-size:12px;display:flex;align-items:center;gap:6px;white-space:nowrap">
      <span id="h-trakt-dot" style="width:8px;height:8px;border-radius:50%;background:#555;display:inline-block;flex-shrink:0"></span>
      <span>Trakt: <span id="h-trakt-txt" style="font-weight:500">checking...</span></span>
    </div>
    <div style="background:var(--card-bg,#0c1120);border:1px solid var(--border-color,#1e2d4a);border-radius:8px;padding:7px 10px;font-size:12px;display:flex;align-items:center;gap:6px;white-space:nowrap">
      <span style="color:#5a7099">Last download:</span> <span id="h-last-txt" style="font-weight:500;margin-left:4px">-</span>
    </div>
  </div>
  <div class="stat-grid">
    <div class="stat"><div class="num" id="s-today">-</div><div class="lbl">In queue</div></div>
    <div class="stat"><div class="num" id="s-sent">-</div><div class="lbl">Sent today</div></div>
    <div class="stat"><div class="num" id="s-waiting">-</div><div class="lbl">Searching</div></div>
    <div class="stat"><div class="num" id="s-interval">-</div><div class="lbl">Next check (min)</div></div>
    <div class="stat"><div class="num" id="s-week">-</div><div class="lbl">Downloaded this week</div></div>
    <div class="stat"><div class="num" id="s-month">-</div><div class="lbl">Downloaded this month</div></div>
    <div class="stat">
      <div style="display:flex;align-items:center;justify-content:center;gap:4px">
        <span id="s-weekgb" style="font-size:22px;font-weight:700;color:#4ade80">-</span>
        <span style="font-size:12px;color:#5a7099">/</span>
        <span id="s-monthgb" style="font-size:22px;font-weight:700;color:#a78bfa">-</span>
      </div>
      <div style="font-size:12px;color:#5a7099;text-align:center;margin-top:4px">GB week / month</div>
    </div>
  </div>
  <div class="card">
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">
      <h2 style="margin:0">Download Queue</h2>
      <div style="display:flex;gap:8px">
        <button class="btn-outline" id="btn-ignore-selected" style="display:none">Ignore Selected</button>
        <button class="btn-outline" id="btn-sync">Sync Today</button>
        <button class="btn-outline" id="btn-xrel-check">xREL Check</button>
        <button class="btn-outline" id="btn-clear">Clear Done</button>
        <button class="btn-red" id="btn-clear-all">Clear All</button>
        <button id="btn-check-now">Check Now</button>
        <button id="btn-refresh">Refresh</button>
      </div>
    </div>
    <div id="queue-cards"><div class="empty">No items yet. Click Sync Today to start.</div></div>
  </div>


  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-rbb')">
      <div style="display:flex;align-items:center;gap:8px">
        <span style="font-size:14px;font-weight:600">Saved Versions</span>
        <span id="rbb-count" style="font-size:12px;color:#5a7099"></span>
      </div>
      <span class="accordion-arrow" id="arr-acc-rbb">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-rbb" style="display:none">
      <p style="font-size:12px;color:#5a7099;margin-bottom:12px">Tracks specific release versions per show, downloads and moves to UserHD automatically.</p>
      <div id="rbb-list"><div class="empty">No active searches.</div></div>
    </div>
  </div>


  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-errors')">
      <div style="display:flex;align-items:center;gap:8px">
        <span style="font-size:14px;font-weight:600">Error Log</span>
        <span id="error-count" style="font-size:12px;color:#f87171"></span>
      </div>
      <span class="accordion-arrow" id="arr-acc-errors">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-errors" style="display:none">
      <p style="font-size:12px;color:#5a7099;margin-bottom:12px">Recent errors and warnings from DDLBot logs.</p>
      <div style="display:flex;gap:8px;margin-bottom:12px;align-items:center">
        <button class="btn-outline" onclick="loadErrorLog()" style="font-size:12px;padding:4px 10px">Refresh</button>
        <span id="userhd-status" style="font-size:12px"></span>
      </div>
      <div id="error-log-list"><div class="empty">Click Refresh to load errors.</div></div>
    </div>
  </div>
</div>

<div id="page-oneoff" class="page">
  <div class="card">
    <h2>One-Off Search</h2>
    <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Search for any show or movie. Results sorted by quality, RapidGator links prioritised.</p>
    <div class="search-box">
      <input type="text" id="oneoff-q" placeholder="e.g. Severance S02E01 or Oppenheimer 2023" />
      <button id="btn-oneoff-search">Search</button>
      <button class="btn-outline" id="btn-oneoff-clear" style="display:none">Clear</button>
    </div>
    <div id="recent-searches" style="display:none;margin-bottom:12px;display:flex;gap:6px;flex-wrap:wrap"></div>
    <div id="oneoff-results"></div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-batch')">
      <h2>📦 Batch Download</h2>
      <span class="accordion-arrow" id="arr-acc-batch">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-batch" style="display:none">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Paste episode links for a full season batch. DDLBot will send to JDownloader, then automatically move completed files to UserHD.</p>
      <div style="display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <div style="flex:1;min-width:160px">
          <label style="font-size:11px;color:#5a7099;display:block;margin-bottom:4px">SHOW NAME</label>
          <input type="text" id="batch-show-name" placeholder="e.g. Man on Fire" style="width:100%;font-size:13px;padding:6px 8px;box-sizing:border-box" />
        </div>
        <div style="flex:1;min-width:120px">
          <label style="font-size:11px;color:#5a7099;display:block;margin-bottom:4px">GROUP</label>
          <input type="text" id="batch-group" placeholder="e.g. FLUX" style="width:100%;font-size:13px;padding:6px 8px;box-sizing:border-box" />
        </div>
      </div>
      <textarea id="batch-links" placeholder="Paste links here, one per line or space-separated..." style="width:100%;height:120px;background:#0d1b2e;border:1px solid #1e2d4a;color:#e2e8f0;border-radius:6px;padding:10px;font-size:12px;font-family:monospace;box-sizing:border-box;resize:vertical"></textarea>
      <div style="margin-top:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <button onclick="batchAnalyse()" class="btn-outline" style="font-size:12px;padding:5px 14px">🔍 Analyse Links</button>
        <button onclick="batchClear()" class="btn-outline" style="font-size:12px;padding:5px 14px;color:#f87171;border-color:#991b1b">✕ Clear</button>
      </div>
      <div id="batch-preview" style="margin-top:14px"></div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-torrent')">
      <h2>⚡ Torrent Search <span style="font-size:11px;color:#5a7099;font-weight:400">(Jackett → qBittorrent)</span></h2>
      <span class="accordion-arrow" id="arr-acc-torrent">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-torrent" style="display:none">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
        <p style="font-size:12px;color:#5a7099;margin:0">Search TorrentLeech and public trackers via Jackett.</p>
        <span id="qb-status-dot" style="font-size:12px;color:#5a7099">&#9679; checking...</span>
      </div>
      <div style="display:flex;gap:8px;margin-bottom:8px">
        <input type="text" id="torrent-q" placeholder="e.g. The Rookie S08E16 or Oppenheimer 2023" style="flex:1" onkeydown="if(event.key==='Enter')searchTorrents()" />
        <button onclick="searchTorrents()" class="btn-outline" style="white-space:nowrap">Search</button>
        <button onclick="clearTorrentSearch()" class="btn-outline" style="white-space:nowrap">Clear</button>
      </div>
      <div style="margin-bottom:12px">
        <label style="font-size:12px;color:#5a7099;cursor:pointer;display:flex;align-items:center;gap:6px">
          <input type="checkbox" id="torrent-all-indexers" style="width:13px;height:13px" />
          Include public trackers (slower — searches all indexers)
        </label>
      </div>
      <div id="torrent-results"></div>
    </div>
  </div>

  <div class="card" style="margin-top:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-watchlist')">
      <h2>&#128197; Watch This List</h2>
      <span class="accordion-arrow" id="arr-acc-watchlist">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-watchlist" style="display:none">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Add movies or specials. DDLBot monitors rlsbb and downloads automatically when found.</p>
      <div style="display:grid;grid-template-columns:2fr 1fr 2fr auto;gap:8px;margin-bottom:12px;align-items:end">
        <div><label style="font-size:11px;color:#5a7099;display:block;margin-bottom:4px">Title</label>
          <input type="text" id="wl-title" placeholder="e.g. Sinners 2025" /></div>
        <div><label style="font-size:11px;color:#5a7099;display:block;margin-bottom:4px">Expected date (optional)</label>
          <input type="date" id="wl-date" /></div>
        <div><label style="font-size:11px;color:#5a7099;display:block;margin-bottom:4px">TMDB link (optional)</label>
          <input type="text" id="wl-tmdb" placeholder="https://www.themoviedb.org/movie/..." /></div>
        <button onclick="addWatchlistItem()" style="padding:8px 16px;white-space:nowrap">+ Add</button>
      </div>
      <div id="watchlist-items"></div>
    </div>
  </div>
</div>

<div id="page-shows" class="page">
  <div class="card" style="margin-bottom:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-shows-list')">
      <h2 style="margin:0">My Shows <span id="shows-count" style="font-size:14px;color:#5a7099;font-weight:400"></span></h2>
      <div style="display:flex;align-items:center;gap:8px">
        <div id="bulk-action-bar" style="display:none;gap:6px;align-items:center;flex-wrap:wrap">
          <span id="bulk-count" style="font-size:12px;color:#5a7099"></span>
          <button class="btn-outline" onclick="bulkAction('pause')" style="font-size:12px;padding:4px 10px">Pause</button>
          <button class="btn-outline" onclick="bulkAction('resume')" style="font-size:12px;padding:4px 10px">Resume</button>
          <button style="font-size:12px;padding:4px 10px;border:1px solid #92400e;background:#78350f;color:#fbbf24;border-radius:6px;cursor:pointer" onclick="bulkAction('hiatus')">Hiatus</button>
          <button style="font-size:12px;padding:4px 10px;border:1px solid #991b1b;background:#7f1d1d;color:#fca5a5;border-radius:6px;cursor:pointer" onclick="bulkAction('ended')">Ended</button>
          <select id="bulk-quality-select" style="font-size:12px;padding:4px 8px;background:#0c1120;border:1px solid #1e2d4a;color:#e2e8f0;border-radius:6px;cursor:pointer">
            <option value="">Set Quality...</option>
            <option value="2160p">2160p</option>
            <option value="1080p">1080p</option>
            <option value="720p">720p</option>
          </select>
          <button class="btn-outline" onclick="bulkSetQuality()" style="font-size:12px;padding:4px 10px">Apply Quality</button>
        </div>
        <button class="btn-outline" onclick="smartHiatusScan();event.stopPropagation()" style="font-size:12px;padding:4px 10px">Smart Hiatus Scan</button>
        <button class="btn-outline" onclick="xrelScanAll();event.stopPropagation()" style="font-size:12px;padding:4px 10px">xREL Scan All</button>
        <span class="accordion-arrow" id="arr-acc-shows-list">&#9650;</span>
      </div>
    </div>
    <div class="accordion-body" id="acc-shows-list" style="display:block;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">All shows use the global schedule by default. Override individual shows here.</p>
      <div id="shows-list"><div class="empty">Loading shows...</div></div>
    </div>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-episode-schedule')">
      <h2 style="margin:0">Episode Schedule</h2>
      <span class="accordion-arrow" id="arr-acc-episode-schedule">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-episode-schedule" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:8px">7-day view. Click an episode to queue it for download.</p>
      <div id="schedule-loading" style="color:#5a7099;font-size:13px;padding:12px 0">
        <span class="spinner"></span> Loading schedule...
      </div>
      <div id="schedule-content" style="display:none">
        <div id="week-days"></div>
      </div>
    </div>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-health-check')">
      <div style="display:flex;align-items:center;gap:8px">
        <span style="font-size:14px;font-weight:600">Show Health Check</span>
        <span id="health-check-count" style="font-size:12px;color:#5a7099"></span>
      </div>
      <span class="accordion-arrow" id="arr-acc-health-check">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-health-check" style="display:none">
      <p style="font-size:12px;color:#5a7099;margin-bottom:12px">Flags shows that may need attention. Click any row to open that show's Edit panel.</p>
      <button class="btn-outline" onclick="runHealthCheck()" style="font-size:12px;padding:4px 10px;margin-bottom:12px">Run Health Check</button>
      <div id="health-check-results"><div class="empty">Click "Run Health Check" to scan your shows.</div></div>
    </div>
  </div>
  <div class="card" style="margin-top:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-templates')">
      <h2 style="margin:0">Queue Templates</h2>
      <span class="accordion-arrow" id="arr-acc-templates">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-templates" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:12px">Save quality and group presets, then apply them to any show instantly.</p>
      <div id="templates-list" style="margin-bottom:16px"><div class="empty">Loading...</div></div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:8px">
        <div><label>Template Name</label><input type="text" id="tpl-name" placeholder="e.g. 4K FLUX" style="margin-top:4px" /></div>
        <div><label>Quality</label>
          <select id="tpl-quality" style="margin-top:4px;width:100%;background:#0c1120;color:#e2e8f0;border:1px solid #1e2d4a;border-radius:6px;padding:8px">
            <option value="">Global default</option>
            <option value="2160p DV.HDR">2160p DV.HDR</option>
            <option value="2160p DV">2160p DV</option>
            <option value="2160p HDR">2160p HDR</option>
            <option value="2160p">2160p</option>
            <option value="1080p">1080p</option>
            <option value="720p">720p</option>
          </select>
        </div>
        <div><label>Window (hours)</label><input type="number" id="tpl-gw" value="2" min="1" max="24" style="margin-top:4px" /></div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:12px">
        <div><label>Group 1</label><input type="text" id="tpl-g1" placeholder="e.g. FLUX" style="margin-top:4px" /></div>
        <div><label>Group 2</label><input type="text" id="tpl-g2" placeholder="optional" style="margin-top:4px" /></div>
        <div><label>Group 3</label><input type="text" id="tpl-g3" placeholder="optional" style="margin-top:4px" /></div>
      </div>
      <button onclick="saveTemplate()">Save Template</button>
    </div>
  </div>
</div>

    <div id="movie-results"></div>
  </div>
</div>
<div id="page-stats" class="page">
  <div class="card" style="margin-bottom:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-uptime')">
      <h2 style="margin:0">📡 Uptime History</h2>
      <span class="accordion-arrow" id="arr-acc-uptime">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-uptime" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:12px">DDLBot health pings recorded every 30 minutes.</p>
      <div id="health-history-display"><div class="empty">Loading...</div></div>
    </div>
  </div>

  <div class="card" style="margin-bottom:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-show-stats')">
      <h2 style="margin:0">Show Statistics</h2>
      <span class="accordion-arrow" id="arr-acc-show-stats">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-show-stats" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Based on your download history.</p>
      <div id="download-sparkline-container" style="margin-bottom:20px"></div>
      <div id="show-stats-list"><div class="empty">Loading...</div></div>
    </div>
  </div>
  <div class="card" style="margin-bottom:16px">
    <div class="accordion-header" onclick="toggleAccordion('acc-search-analytics')">
      <h2 style="margin:0">Search Analytics</h2>
      <span class="accordion-arrow" id="arr-acc-search-analytics">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-search-analytics" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Success rates and average time to find each show.</p>
      <div id="search-analytics-list"><div class="empty">Loading...</div></div>
    </div>
  </div>
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-reliability')">
      <h2 style="margin:0">Release Group Reliability</h2>
      <span class="accordion-arrow" id="arr-acc-reliability">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-reliability" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Track which release groups consistently deliver working downloads.</p>
      <div id="reliability-list"><div class="empty">Loading...</div></div>
    </div>
  </div>
</div>


<div id="page-wrestling" class="page">
  <div class="card" style="margin-bottom:16px">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:8px">
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <span style="font-size:12px;color:#5a7099">Shows:</span>
        <label style="font-size:12px;display:flex;align-items:center;gap:4px"><input type="checkbox" id="wr-raw" onchange="saveWrestlingConfig()" checked /> Raw</label>
        <label style="font-size:12px;display:flex;align-items:center;gap:4px"><input type="checkbox" id="wr-nxt" onchange="saveWrestlingConfig()" checked /> NXT</label>
        <label style="font-size:12px;display:flex;align-items:center;gap:4px"><input type="checkbox" id="wr-sd" onchange="saveWrestlingConfig()" checked /> SmackDown</label>
        <label style="font-size:12px;display:flex;align-items:center;gap:4px"><input type="checkbox" id="wr-dynamite" onchange="saveWrestlingConfig()" checked /> Dynamite</label>
        <span style="color:#3a5070;margin-left:4px">|</span>
        <label style="font-size:12px;color:#5a7099">Size limit:</label>
        <input type="number" id="wr-threshold" value="10" min="5" max="30" style="width:55px;font-size:12px;padding:3px 6px" onchange="saveWrestlingConfig()" /> GB
      </div>
      <div style="display:flex;gap:8px">
        <button onclick="wrestlingScanNow()" class="btn-outline" style="font-size:12px;padding:5px 12px">⟳ Scan Now</button>
        <button onclick="wrestlingClearResults()" class="btn-outline" style="font-size:12px;padding:5px 12px;color:#f87171;border-color:#991b1b">✕ Clear Results</button>
      </div>
    </div>
    <div id="wrestling-results">
      <div style="color:#3a5070;font-size:13px">Loading...</div>
    </div>
    <div style="margin-top:20px;padding-top:16px;border-top:1px solid #1e2d4a">
      <div style="display:flex;gap:16px">
        <div style="flex:1">
          <h3 style="font-size:13px;font-weight:600;color:#a78bfa;margin-bottom:10px">WWE PPVs</h3>
          <div id="ppv-wwe-list"></div>
          <div style="display:flex;gap:6px;margin-top:8px">
            <input type="text" id="ppv-wwe-name" placeholder="e.g. WWE Backlash 2026" style="flex:1;font-size:12px;padding:5px 8px" />
            <input type="date" id="ppv-wwe-date" style="font-size:12px;padding:5px 8px" />
            <button onclick="addPPV('WWE')" style="font-size:12px;padding:5px 10px;white-space:nowrap">+ Add</button>
          </div>
        </div>
        <div style="flex:1">
          <h3 style="font-size:13px;font-weight:600;color:#22d3ee;margin-bottom:10px">AEW PPVs</h3>
          <div id="ppv-aew-list"></div>
          <div style="display:flex;gap:6px;margin-top:8px">
            <input type="text" id="ppv-aew-name" placeholder="e.g. AEW Dynasty 2026" style="flex:1;font-size:12px;padding:5px 8px" />
            <input type="date" id="ppv-aew-date" style="font-size:12px;padding:5px 8px" />
            <button onclick="addPPV('AEW')" style="font-size:12px;padding:5px 10px;white-space:nowrap">+ Add</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<div id="page-hiatus" class="page">
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-hiatus-list')" style="cursor:pointer">
      <div style="display:flex;align-items:center;justify-content:space-between;width:100%">
        <h2 style="margin:0">Hiatus Shows <span id="hiatus-count" style="font-size:14px;color:#5a7099;font-weight:400"></span></h2>
        <div style="display:flex;align-items:center;gap:8px">
          <button class="btn-outline" id="hiatus-sort-alpha" onclick="event.stopPropagation();setHiatusSort('alpha')" style="font-size:11px;padding:3px 8px">A-Z</button>
          <button class="btn-outline" id="hiatus-sort-newest" onclick="event.stopPropagation();setHiatusSort('newest')" style="font-size:11px;padding:3px 8px">Newest</button>
          <button class="btn-outline" id="hiatus-sort-oldest" onclick="event.stopPropagation();setHiatusSort('oldest')" style="font-size:11px;padding:3px 8px">Oldest</button>
          <span class="accordion-arrow" id="arr-acc-hiatus-list">&#9660;</span>
        </div>
      </div>
    </div>
    <div class="accordion-body" id="acc-hiatus-list" style="display:none;margin-top:12px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Shows on hiatus are not searched or queued. Restore them when new seasons begin.</p>
      <div id="hiatus-list"><div class="empty">Loading...</div></div>
    </div>
  </div>
</div>
<div id="page-history" class="page">
  <div class="card">
    <h2>Download History</h2>
    <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Every episode ever sent to JDownloader. This list is permanent and used to prevent re-downloads.</p>
    <div style="display:flex;gap:10px;margin-bottom:16px">
      <input type="text" id="history-search" placeholder="Search by show, release name, quality..." style="flex:1" oninput="filterHistory()" />
      <select id="history-quality-filter" onchange="filterHistory()" style="font-size:13px;padding:6px 10px;background:#0c1120;border:1px solid #1e2d4a;border-radius:7px;color:#c8d4e8">
        <option value="">All qualities</option>
        <option value="2160p">2160p</option>
        <option value="1080p">1080p</option>
        <option value="720p">720p</option>
      </select>
      <select id="history-source-filter" onchange="filterHistory()" style="font-size:13px;padding:6px 10px;background:#0c1120;border:1px solid #1e2d4a;border-radius:7px;color:#c8d4e8">
        <option value="">All sources</option>
        <option value="saved_version">Saved Versions</option>
        <option value="oneoff">One-Off</option>
        <option value="torrent">Torrent</option>
      </select>
      <button class="btn-outline" onclick="document.getElementById('history-search').value='';document.getElementById('history-quality-filter').value='';document.getElementById('history-source-filter').value='';filterHistory()">Clear</button>
      <button class="btn-outline" id="btn-history-sort" onclick="toggleHistorySort()">Newest First</button>
    </div>
    <table>
      <thead><tr><th>Show</th><th>Episode</th><th>Quality</th><th>Host</th><th>Downloaded</th><th>Watched</th><th></th></tr></thead>
      <tbody id="history-body"><tr><td colspan="7" class="empty">No history yet.</td></tr></tbody>
    </table>
  </div>
</div>

<div id="page-settings" class="page">
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-jd')">
      <h2>MyJDownloader</h2>
      <span class="accordion-arrow" id="arr-acc-jd">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-jd" style="display:none">
      <div class="form-row">
        <div><label>Email</label><input type="text" id="jd-email" placeholder="MyJDownloader email" /></div>
        <div><label>Password</label><input type="password" id="jd-pass" placeholder="MyJDownloader password" /></div>
      </div>
      <div style="margin-bottom:12px"><label>Device Name</label><input type="text" id="jd-device" placeholder="e.g. MY_PC" /></div>
      <div style="display:flex;gap:8px">
        <button id="btn-save-jd">Save</button>
        <button class="btn-outline" id="btn-test-jd">Test Connection</button>
      </div>
      <div id="jd-test-result" style="margin-top:10px;font-size:13px"></div>
    </div>
  </div>
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-quality')">
      <h2>Quality and Fallback</h2>
      <span class="accordion-arrow" id="arr-acc-quality">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-quality" style="display:none">
      <div style="margin-bottom:12px">
        <label>Fallback wait time in minutes</label>
        <input type="number" id="fallback-mins" placeholder="120" style="max-width:120px;margin-top:4px" />
      </div>
      <div style="margin-bottom:12px">
        <label>Search for episode for how many days after air date</label>
        <input type="number" id="search-days" placeholder="3" style="max-width:120px;margin-top:4px" />
      </div>
      <div style="margin-bottom:12px">
        <label>Alert after how many hours if episode not found (0 = disabled)</label>
        <input type="number" id="not-found-hours" placeholder="0" style="max-width:120px;margin-top:4px" />
      </div>
      <div style="margin-bottom:12px">
        <label>Auto-sync time (daily, leave blank to disable)</label>
        <input type="time" id="auto-sync-time" style="max-width:140px;margin-top:4px" />
      </div>
      <div style="margin-bottom:12px">
        <label>Release group blacklist (comma-separated, e.g. YIFY,EVO)</label>
        <input type="text" id="group-blacklist" placeholder="e.g. YIFY,EVO,FGT" style="margin-top:4px" />
      </div>
      <div style="margin-bottom:12px">
        <label style="display:flex;align-items:center;gap:8px;cursor:pointer">
          <input type="checkbox" id="filter-foreign" style="width:16px;height:16px" />
          Filter foreign language releases (FRENCH, GERMAN, SPANISH etc.)
        </label>
      </div>
      <div style="margin-bottom:12px">
        <label>Release group reputation feed</label>
        <p style="font-size:12px;color:#5a7099;margin-top:4px">Known bad groups are automatically blacklisted. Updated weekly.</p>
        <button class="btn-outline" onclick="viewReputationFeed()" style="margin-top:6px;font-size:12px">View Bad Groups List</button>
      </div>
      <button id="btn-save-quality">Save</button>
    </div>
  </div>
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-notifications')">
      <h2>Notifications</h2>
      <span class="accordion-arrow" id="arr-acc-notifications">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-notifications" style="display:none">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Mac notifications are always on. Pushover requires an account at pushover.net.</p>
      <div style="margin-bottom:12px">
        <label>Pushover User Key</label>
        <input type="text" id="pushover-user-key" placeholder="Your Pushover user key" style="margin-top:4px" />
      </div>
      <div style="margin-bottom:12px">
        <label>Pushover API Token</label>
        <input type="text" id="pushover-api-token" placeholder="Your app API token" style="margin-top:4px" />
      </div>
      <div style="display:flex;gap:8px">
        <button id="btn-save-notifications">Save</button>
        <button class="btn-outline" id="btn-test-notification">Test Notification</button>
      </div>
      <div id="notification-test-result" style="margin-top:10px;font-size:13px"></div>
    </div>
  </div>
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-schedule')">
      <h2>Schedule</h2>
      <span class="accordion-arrow" id="arr-acc-schedule">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-schedule" style="display:none">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Unchecked days use the fallback interval instead of the schedule below.</p>
      <div style="display:flex;gap:20px;flex-wrap:wrap;margin-bottom:16px">
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-0" value="0" style="width:18px;height:18px" /> Sun</label>
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-1" value="1" style="width:18px;height:18px" /> Mon</label>
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-2" value="2" style="width:18px;height:18px" /> Tue</label>
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-3" value="3" style="width:18px;height:18px" /> Wed</label>
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-4" value="4" style="width:18px;height:18px" /> Thu</label>
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-5" value="5" style="width:18px;height:18px" /> Fri</label>
        <label style="display:flex;flex-direction:column;align-items:center;gap:6px;font-size:13px;cursor:pointer"><input type="checkbox" id="day-6" value="6" style="width:18px;height:18px" /> Sat</label>
      </div>
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:16px">
        <label style="font-size:13px;color:#5a7099;white-space:nowrap">Fallback interval (minutes) for unchecked days:</label>
        <input type="number" id="inactive-interval" value="360" min="60" style="max-width:100px" />
      </div>
      <button id="btn-save-days" style="margin-bottom:24px">Save Active Days</button>
      <hr style="border:none;border-top:1px solid #1e2d4a;margin-bottom:20px">
      <p style="font-size:13px;color:#5a7099;margin-bottom:16px">Global Check Schedule - add as many time windows as you need.</p>
      <div id="schedule-windows"></div>
      <button class="btn-outline" id="btn-add-window" style="margin-top:8px">+ Add Window</button>
      <div style="margin-top:20px"><button id="btn-save-schedule">Save Schedule</button></div>
    </div>
  </div>
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-appearance')">
      <h2>Appearance</h2>
      <span class="accordion-arrow" id="arr-acc-appearance">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-appearance" style="display:none">
      <div style="margin-bottom:16px">
        <label>iCloud Backup</label>
        <p style="font-size:12px;color:#5a7099;margin-top:4px">Auto-backs up every 48h to ~/iCloud Drive/DDLBot Backups/</p>
        <button onclick="backupNow()" class="btn-outline" style="margin-top:8px;font-size:13px">Backup Now</button>
        <span id="backup-result" style="font-size:12px;color:#5a7099;margin-left:10px"></span>
      </div>
      <div style="margin-bottom:16px">
        <label>TMDB API Key (for show artwork)</label>
        <div style="display:flex;gap:8px;margin-top:4px">
          <input type="text" id="tmdb-key" placeholder="Paste your TMDB v3 API key" />
          <button onclick="saveTmdbKey()" style="white-space:nowrap">Save Key</button>
        </div>
      </div>
      <div style="margin-bottom:16px;padding-top:16px;border-top:1px solid #1e2d4a">
        <label>Trakt.tv Integration</label>
        <p style="font-size:12px;color:#5a7099;margin-top:4px">Connected as: <span id="trakt-username" style="color:#4ade80">checking...</span></p>
        <div style="display:flex;align-items:center;gap:12px;margin-top:12px">
          <span style="font-size:13px;color:#5a7099">Watched mode:</span>
          <select id="trakt-watched-mode" onchange="saveTraktMode()" style="font-size:13px;padding:6px 10px;background:#0c1120;border:1px solid #1e2d4a;border-radius:7px;color:#c8d4e8">
            <option value="manual">Manual — tick in history when watched</option>
            <option value="auto">Automatic — mark watched on download</option>
          </select>
        </div>
      </div>
      <div style="margin-bottom:16px">
        <label>Theme</label>
        <div style="display:flex;align-items:center;gap:12px;margin-top:8px">
          <span style="font-size:13px;color:#5a7099">Dark</span>
          <div id="theme-toggle" onclick="toggleTheme();event.stopPropagation()" style="width:48px;height:26px;border-radius:13px;background:#1e2d4a;cursor:pointer;position:relative;transition:background 0.2s;border:1px solid #312e6e">
            <div id="theme-knob" style="width:20px;height:20px;border-radius:50%;background:#a78bfa;position:absolute;top:2px;left:2px;transition:left 0.2s"></div>
          </div>
          <span style="font-size:13px;color:#5a7099">Light</span>
        </div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:8px">
        <div>
          <label>Dark mode wallpaper</label>
          <div style="margin-top:8px;display:flex;gap:8px;align-items:center">
            <input type="file" id="wallpaper-dark" accept="image/*" style="font-size:12px;width:auto;padding:6px" onchange="uploadWallpaper(this,'dark')" />
            <button class="btn-outline" onclick="clearWallpaper('dark')" style="font-size:12px;padding:6px 10px;white-space:nowrap">Clear</button>
          </div>
          <div id="wallpaper-dark-preview" style="margin-top:8px;font-size:12px;color:#5a7099"></div>
        </div>
        <div>
          <label>Light mode wallpaper</label>
          <div style="margin-top:8px;display:flex;gap:8px;align-items:center">
            <input type="file" id="wallpaper-light" accept="image/*" style="font-size:12px;width:auto;padding:6px" onchange="uploadWallpaper(this,'light')" />
            <button class="btn-outline" onclick="clearWallpaper('light')" style="font-size:12px;padding:6px 10px;white-space:nowrap">Clear</button>
          </div>
          <div id="wallpaper-light-preview" style="margin-top:8px;font-size:12px;color:#5a7099"></div>
        </div>
      </div>
    </div>
  </div>
  <div class="card">
    <div class="accordion-header" onclick="toggleAccordion('acc-security')">
      <h2>🔒 Security & Access</h2>
      <span class="accordion-arrow" id="arr-acc-security">&#9660;</span>
    </div>
    <div class="accordion-body" id="acc-security" style="display:none">
      <div id="security-status" style="margin-bottom:16px;font-size:13px;color:#5a7099">Loading...</div>
      <div style="margin-bottom:16px">
        <label style="display:block;margin-bottom:8px;font-weight:600">Set Password</label>
        <p style="font-size:12px;color:#5a7099;margin-bottom:10px">Protect DDLBot with a password. Whitelisted IPs (home, Tailscale) are never prompted.</p>
        <div style="display:flex;gap:8px;align-items:center">
          <input type="password" id="ddlbot-password" placeholder="New password (min 4 chars)" style="flex:1" />
          <button onclick="setDDLBotPassword()" style="white-space:nowrap;padding:8px 16px">Enable</button>
          <button class="btn-outline" onclick="disableDDLBotAuth()" style="white-space:nowrap;padding:8px 16px;color:#f87171;border-color:#991b1b">Disable</button>
        </div>
      </div>
      <div id="readonly-url-section" style="display:none;margin-top:16px;padding:12px;background:#080b14;border:1px solid #1e2d4a;border-radius:8px">
        <label style="display:block;margin-bottom:6px;font-weight:600;font-size:13px">Read-Only Share URL</label>
        <p style="font-size:12px;color:#5a7099;margin-bottom:8px">Share this with family/friends — view-only, no controls.</p>
        <div style="display:flex;gap:8px">
          <input type="text" id="readonly-url" readonly style="flex:1;font-size:11px;font-family:monospace;color:#a78bfa" />
          <button class="btn-outline" onclick="copyReadonlyUrl()" style="font-size:12px;padding:6px 12px">Copy</button>
        </div>
      </div>
    </div>
  </div>
  <div class="card" style="margin-top:16px">
    <div style="display:flex;align-items:center;justify-content:space-between;padding:4px 0">
      <div>
        <div style="font-size:14px;font-weight:600;color:#e2e8f0">DDLBot <span style="color:#a78bfa">v8.0</span></div>
        <div style="font-size:12px;color:#3a5070;margin-top:4px">one Bot to download them all</div>
        <div style="font-size:11px;color:#3a5070;margin-top:2px">Python / Flask / APScheduler &nbsp;&bull;&nbsp; Running on macOS</div>
      </div>
      <div style="font-size:11px;color:#3a5070;text-align:right">
        <div>JSON storage</div>
        <div style="margin-top:2px">SQLite in v9.0</div>
      </div>
    </div>
  </div>
</div>

<script src="/static/ddlbot.js"></script>
<script>
if ('serviceWorker' in navigator) {
  window.addEventListener('load', function() {
    navigator.serviceWorker.register('/static/sw.js').then(function(reg) {
      console.log('DDLBot SW registered');
    }).catch(function(e) {
      console.log('SW registration failed:', e);
    });
  });
}
</script>
<div id="mobile-nav" style="display:none;position:fixed;bottom:0;left:0;right:0;background:#0e1526;border-top:1px solid #1a2540;padding:8px 0;z-index:200;justify-content:space-around">
  <div onclick="showPage('dashboard')" style="display:flex;flex-direction:column;align-items:center;gap:2px;cursor:pointer;color:#5a7099;font-size:10px;padding:4px 12px" class="mob-nav-btn" data-page="dashboard">
    <span style="font-size:18px">&#8962;</span>Home
  </div>
  <div onclick="showPage('shows')" style="display:flex;flex-direction:column;align-items:center;gap:2px;cursor:pointer;color:#5a7099;font-size:10px;padding:4px 12px" class="mob-nav-btn" data-page="shows">
    <span style="font-size:18px">&#9654;</span>Shows
  </div>
  <div onclick="showPage('hiatus')" style="display:flex;flex-direction:column;align-items:center;gap:2px;cursor:pointer;color:#5a7099;font-size:10px;padding:4px 12px" class="mob-nav-btn" data-page="hiatus">
    <span style="font-size:18px">&#9646;&#9646;</span>Hiatus
  </div>
  <div onclick="showPage('history')" style="display:flex;flex-direction:column;align-items:center;gap:2px;cursor:pointer;color:#5a7099;font-size:10px;padding:4px 12px" class="mob-nav-btn" data-page="history">
    <span style="font-size:18px">&#128196;</span>History
  </div>
  <div onclick="showPage('settings')" style="display:flex;flex-direction:column;align-items:center;gap:2px;cursor:pointer;color:#5a7099;font-size:10px;padding:4px 12px" class="mob-nav-btn" data-page="settings">
    <span style="font-size:18px">&#9881;</span>Settings
  </div>
</div>
  <div id="show-detail-modal" style="display:none;position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.8);z-index:1001;justify-content:center;align-items:flex-start;padding-top:60px;overflow-y:auto">
    <div style="background:#0c1120;border:1px solid #1e2d4a;border-radius:16px;padding:28px;max-width:700px;width:100%;margin:0 20px 40px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
        <h2 id="show-detail-title" style="font-size:18px;color:#e2e8f0;margin:0"></h2>
        <button onclick="closeShowDetail()" style="background:none;border:none;color:#5a7099;font-size:22px;cursor:pointer">&#10005;</button>
      </div>
      <div id="show-detail-content"></div>
    </div>
  </div>
</body>
</html>"""

LOGIN_PAGE = '''<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DDLBot — Login</title>
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { background: #080b14; color: #e2e8f0; font-family: -apple-system, BlinkMacSystemFont, sans-serif;
  display: flex; align-items: center; justify-content: center; min-height: 100vh; }
.login-card { background: #0c1120; border: 1px solid #1e2d4a; border-radius: 16px;
  padding: 40px; width: 100%; max-width: 360px; }
h1 { font-size: 22px; font-weight: 700; color: #a78bfa; margin-bottom: 6px; }
p { font-size: 13px; color: #5a7099; margin-bottom: 28px; }
input { width: 100%; background: #080b14; border: 1px solid #1e2d4a; border-radius: 8px;
  padding: 12px 14px; color: #e2e8f0; font-size: 15px; outline: none; }
input:focus { border-color: #a78bfa; }
button { width: 100%; background: #a78bfa; border: none; border-radius: 8px;
  padding: 12px; color: #080b14; font-size: 15px; font-weight: 700; cursor: pointer; margin-top: 14px; }
button:hover { background: #c4b5fd; }
.error { color: #f87171; font-size: 13px; margin-top: 12px; text-align: center; }
</style>
</head>
<body>
<div class="login-card">
  <h1>📺 DDLBot</h1>
  <p>Enter password to continue</p>
  <form method="POST" action="/login">
    <input type="password" name="password" placeholder="Password" autofocus />
    <input type="hidden" name="next" value="{{ next }}" />
    <button type="submit">Login</button>
  </form>
  {% if error %}<div class="error">{{ error }}</div>{% endif %}
</div>
</body>
</html>'''

@app.before_request
def check_auth():
    """Auth middleware — runs before every request."""
    # Rate limiting for API routes
    if request.path.startswith("/api/"):
        ip = request.remote_addr or "unknown"
        if not _check_rate_limit(ip):
            return jsonify({"error": "rate_limited", "message": "Too many requests"}), 429
    # Always allow login page and static assets
    if request.path in ("/login", "/logout") or request.path.startswith("/static/"):
        return None
    from auth import is_authenticated, is_whitelisted_ip, get_client_ip, load_auth_config
    cfg = load_auth_config()
    if not cfg.get("enabled"):
        return None  # Auth disabled
    auth, is_readonly = is_authenticated()
    if auth:
        # Attach readonly flag for use in routes
        request.ddlbot_readonly = is_readonly
        return None
    # Not authenticated
    if request.path.startswith("/api/"):
        return jsonify({"error": "unauthorized", "login_required": True}), 401
    return redirect("/login?next=" + request.path)

@app.route("/login", methods=["GET", "POST"])
def login():
    from auth import check_password, create_session, load_auth_config
    cfg = load_auth_config()
    next_url = request.args.get("next", "/")
    if request.method == "POST":
        password = request.form.get("password", "")
        next_url = request.form.get("next", "/")
        if check_password(password):
            token = create_session()
            resp = make_response(redirect(next_url or "/"))
            resp.set_cookie("ddlbot_session", token, max_age=30*24*3600, httponly=True, samesite="Lax")
            logger.info(f"DDLBot login successful from {request.remote_addr}")
            return resp
        return render_template_string(LOGIN_PAGE, next=next_url, error="Incorrect password")
    return render_template_string(LOGIN_PAGE, next=next_url, error=None)

@app.route("/logout")
def logout():
    from auth import load_sessions, save_sessions
    token = request.cookies.get("ddlbot_session")
    if token:
        sessions = load_sessions()
        sessions.pop(token, None)
        save_sessions(sessions)
    resp = make_response(redirect("/"))
    resp.delete_cookie("ddlbot_session")
    return resp

@app.route("/api/auth-status")
def api_auth_status():
    """Return current auth config (for settings page)."""
    from auth import load_auth_config, is_authenticated, get_client_ip, is_whitelisted_ip
    cfg = load_auth_config()
    ip = get_client_ip()
    auth, is_readonly = is_authenticated()
    return jsonify({
        "enabled": cfg.get("enabled", False),
        "readonly_token": cfg.get("readonly_token") if cfg.get("enabled") else None,
        "ip": ip,
        "ip_whitelisted": is_whitelisted_ip(ip),
        "is_readonly": is_readonly
    })

@app.route("/api/auth-setup", methods=["POST"])
def api_auth_setup():
    """Set or change DDLBot password."""
    try:
        from auth import set_password, load_auth_config, is_whitelisted_ip, get_client_ip
        # Only allow from whitelisted IPs
        if not is_whitelisted_ip(get_client_ip()):
            return jsonify({"success": False, "error": "Can only change password from local network"}), 403
        data = request.json
        password = data.get("password", "").strip()
        if len(password) < 4:
            return jsonify({"success": False, "error": "Password must be at least 4 characters"})
        readonly_token = set_password(password)
        readonly_url = f"http://{request.host}/?token={readonly_token}"
        logger.info("DDLBot password updated")
        return jsonify({"success": True, "readonly_url": readonly_url})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/auth-disable", methods=["POST"])
def api_auth_disable():
    """Disable authentication."""
    try:
        from auth import load_auth_config, save_auth_config, is_whitelisted_ip, get_client_ip
        if not is_whitelisted_ip(get_client_ip()):
            return jsonify({"success": False, "error": "Can only disable auth from local network"}), 403
        cfg = load_auth_config()
        cfg["enabled"] = False
        save_auth_config(cfg)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/")
def index():
    return PAGE

@app.route("/api/queue")
def api_queue():
    return jsonify(load_queue())

@app.route("/api/interval")
def api_interval():
    try:
        from scheduler import get_current_interval
        return jsonify({"interval": get_current_interval()})
    except:
        return jsonify({"interval": 60})

@app.route("/api/sync-today", methods=["POST"])
def api_sync_today():
    try:
        from tmdb import get_shows_for_date as tmdb_get_shows
        from scheduler import add_to_queue
        from datetime import date
        shows = tmdb_get_shows(date.today())
        added = 0
        for show in shows:
            add_to_queue(show["name"], show["season"], show["episode"], show["search_term"], show["air_date"])
            added += 1
        return jsonify({"success": True, "added": added})
    except Exception as e:
        logger.error(f"Sync error: {e}")
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/clear-completed", methods=["POST"])
def api_clear_completed():
    try:
        from scheduler import clear_completed
        clear_completed()
    except:
        queue = load_queue()
        queue = {k: v for k, v in queue.items() if v.get("status") not in ("sent", "failed", "expired")}
        save_queue(queue)
    return jsonify({"success": True})

@app.route("/api/clear-all", methods=["POST"])
def api_clear_all():
    try:
        from scheduler import clear_all
        clear_all()
    except:
        save_queue({})
    return jsonify({"success": True})

@app.route("/api/history")
def api_history():
    try:
        from scheduler import get_history
        return jsonify(get_history())
    except:
        return jsonify({})

@app.route("/api/batch-analyse", methods=["POST"])
def api_batch_analyse():
    """Parse pasted links and extract show/episode metadata from filenames."""
    import re
    data = request.get_json()
    raw = data.get("links", "")
    manual_show = data.get("show_name", "").strip()
    manual_group = data.get("group", "").strip()
    # Split on whitespace, newlines, or common separators
    urls = [u.strip() for u in re.split(r'[\s,]+', raw) if u.strip().startswith("http")]
    if not urls:
        return jsonify({"success": False, "error": "No valid URLs found"})

    episodes = []
    show_name = None
    season = None
    quality = None
    group = None

    for url in urls:
        # Extract filename from URL
        fname = url.rstrip("/").split("/")[-1]
        # Remove extension
        base = re.sub(r'\.(mkv|mp4|avi)$', '', fname, flags=re.IGNORECASE)

        # Extract SxxExx
        ep_match = re.search(r'S(\d{2})E(\d{2})', base, re.IGNORECASE)
        if not ep_match:
            continue
        s = int(ep_match.group(1))
        e = int(ep_match.group(2))

        # Extract show name (everything before SxxExx, dots/dashes to spaces)
        show_part = base[:ep_match.start()].strip(".-_ ")
        sn = re.sub(r'[\.\-_]', ' ', show_part).strip()

        # Extract quality
        q_match = re.search(r'(2160p|1080p|720p|480p)', base, re.IGNORECASE)
        q = q_match.group(1) if q_match else "unknown"

        # Extract group (last part after final dash)
        g_match = re.search(r'-([A-Za-z0-9]+)$', base)
        g = g_match.group(1) if g_match else "unknown"

        if not show_name:
            show_name = sn
            season = s
            quality = q
            group = manual_group if manual_group else g

        episodes.append({
            "episode": e,
            "season": s,
            "filename": fname,
            "url": url,
            "quality": q,
            "group": g
        })

    if not episodes:
        return jsonify({"success": False, "error": "Could not parse episode info from links"})

    episodes.sort(key=lambda x: x["episode"])

    if manual_show:
        show_name = manual_show
    if manual_group:
        group = manual_group

    return jsonify({
        "success": True,
        "show_name": show_name,
        "season": season,
        "quality": quality,
        "group": group,
        "episode_count": len(episodes),
        "episodes": episodes,
        "urls": urls
    })


@app.route("/api/batch-send", methods=["POST"])
def api_batch_send():
    """Send batch links to JDownloader and set up file monitoring."""
    import re, json, os
    data = request.get_json()
    show_name = data.get("show_name", "")
    season = int(data.get("season", 1))
    quality = data.get("quality", "unknown")
    group = data.get("group", "unknown")
    urls = data.get("urls", [])
    episode_count = data.get("episode_count", len(urls))

    if not urls or not show_name:
        return jsonify({"success": False, "error": "Missing show name or links"})

    try:
        from jdownloader import send_to_jdownloader
        package_name = f"{show_name} S{season:02d}"
        sent = 0
        for url in urls:
            if send_to_jdownloader(url, package_name=package_name):
                sent += 1

        if sent == 0:
            return jsonify({"success": False, "error": "JDownloader send failed for all links"})

        # Write to batch_jobs.json for monitoring
        batch_jobs_path = "data/batch_jobs.json"
        try:
            with open(batch_jobs_path) as f:
                jobs = json.load(f)
        except:
            jobs = []

        jobs.append({
            "show_name": show_name,
            "season": season,
            "quality": quality,
            "group": group,
            "episode_count": episode_count,
            "urls": urls,
            "sent_count": sent,
            "sent_at": datetime.now().isoformat(),
            "status": "downloading",
            "package_name": package_name
        })
        with open(batch_jobs_path, "w") as f:
            json.dump(jobs, f, indent=2)

        logger.info(f"Batch: sent {sent}/{len(urls)} links for {show_name} S{season:02d} to JDownloader")

        # Start background thread to monitor JD and auto-move when complete
        import threading
        def _monitor_and_move():
            import time, shutil
            downloads_dir = os.path.expanduser("~/Downloads")
            expected = episode_count
            logger.info(f"Batch monitor: waiting for {expected} files for {package_name}")
            timed_out = True
            for _ in range(180):  # Wait up to 90 minutes
                time.sleep(30)
                if not os.path.exists("/Volumes/YOUR_DRIVE"):
                    continue
                try:
                    files = [f for f in os.listdir(downloads_dir)
                             if re.search(r'\.(mkv|mp4|avi)$', f, re.IGNORECASE)
                             and re.search(r'S%02dE\d{2}' % season, f, re.IGNORECASE)]
                    if len(files) >= expected:
                        logger.info(f"Batch monitor: {len(files)} files ready, moving to UserHD")
                        show_folder = show_name.replace(" ", ".")
                        dest_dir = f"/Volumes/UserHD/TV/{show_folder}/S{season:02d}"
                        os.makedirs(dest_dir, exist_ok=True)
                        moved = []
                        total_size = 0
                        for fname in files:
                            src = os.path.join(downloads_dir, fname)
                            dst = os.path.join(dest_dir, fname)
                            try:
                                size = os.path.getsize(src)
                                shutil.move(src, dst)
                                moved.append(fname)
                                total_size += size
                                logger.info(f"Batch: moved {fname} -> {dest_dir}")
                            except Exception as e:
                                logger.warning(f"Batch move error {fname}: {e}")
                        if moved:
                            try:
                                from scheduler import add_to_history
                                import re as _re
                                per_ep_size = total_size / len(moved) / (1024**2)
                                for fname in moved:
                                    ep_match = _re.search(r'S(\d{2})E(\d{2})', fname, _re.IGNORECASE)
                                    ep_num = int(ep_match.group(2)) if ep_match else 0
                                    add_to_history(
                                        show_name, season, ep_num, quality,
                                        "batch", group, per_ep_size,
                                        release_name=fname.rsplit('.', 1)[0]
                                    )
                            except Exception as e:
                                logger.warning(f"Batch history error: {e}")
                            try:
                                from notifications import notify_pushover
                                notify_pushover(f"{show_name} S{season:02d} — {len(moved)} episodes moved to UserHD ({group})")
                            except:
                                pass
                            # Mark all episodes as watched on TMDB
                            try:
                                from tmdb import mark_episode_watched_tmdb
                                import re as _re2
                                for fname in moved:
                                    ep_match = _re2.search(r'S(\d{2})E(\d{2})', fname, _re2.IGNORECASE)
                                    if ep_match:
                                        ep_num = int(ep_match.group(2))
                                        mark_episode_watched_tmdb(show_name, season, ep_num)
                                logger.info(f"Batch: marked {len(moved)} episodes watched on TMDB for {show_name}")
                            except Exception as e:
                                logger.warning(f"Batch TMDB watched error: {e}")
                            # Move show to hiatus
                            try:
                                from scheduler import load_show_schedules, save_show_schedules
                                from datetime import datetime as _dt
                                schedules = load_show_schedules()
                                if show_name in schedules:
                                    schedules[show_name]["status"] = "hiatus"
                                    schedules[show_name]["hiatus_since"] = _dt.now().isoformat()
                                    save_show_schedules(schedules)
                                    logger.info(f"Batch: moved {show_name} to hiatus after S{season:02d} batch download")
                            except Exception as e:
                                logger.warning(f"Batch hiatus error: {e}")
                            timed_out = False
                            break
                except Exception as e:
                    logger.warning(f"Batch monitor error: {e}")
            if timed_out:
                logger.warning(f"Batch monitor: timed out waiting for {package_name}")

        t = threading.Thread(target=_monitor_and_move, daemon=True)
        t.start()

        return jsonify({"success": True, "sent": sent, "total": len(urls)})

    except Exception as e:
        logger.error(f"Batch send error: {e}")
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/oneoff-search")
def api_oneoff_search():
    term = request.args.get("q", "")
    if not term:
        return jsonify([])
    try:
        from scraper import search_rlsbb
        results = search_rlsbb(term)
        return jsonify(results)
    except Exception as e:
        logger.error(f"Search error: {e}")
        return jsonify([])

@app.route("/api/oneoff-send", methods=["POST"])
def api_oneoff_send():
    data = request.json
    url = data.get("url")
    title = data.get("title", "One-Off Download")
    file_size_mb = data.get("file_size_mb", 0)
    quality = data.get("quality", "unknown")
    host = data.get("host", "manual")
    if not url:
        return jsonify({"success": False, "error": "No URL provided"})
    try:
        from jdownloader import send_to_jdownloader
        from scheduler import add_to_history
        success = send_to_jdownloader(url, package_name=title)
        if success:
            add_to_history("ONEOFF: " + title, 0, 0, quality, host, title, file_size_mb)
        return jsonify({"success": success})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# ── Watch This List ────────────────────────────────────────────────────────────
WATCHLIST_PATH = "data/watch_this.json"

def load_watch_this():
    try:
        with open(WATCHLIST_PATH) as f:
            return json.load(f)
    except:
        return []

def save_watch_this(items):
    with open(WATCHLIST_PATH, "w") as f:
        json.dump(items, f, indent=2)

@app.route("/api/watch-this", methods=["GET"])
def api_get_watch_this():
    return jsonify(load_watch_this())

@app.route("/api/watch-this", methods=["POST"])
def api_add_watch_this():
    try:
        data = request.json
        title = data.get("title", "").strip()
        if not title:
            return jsonify({"success": False, "error": "Title required"})
        items = load_watch_this()
        import secrets as _s
        item = {
            "id": _s.token_hex(6),
            "title": title,
            "expected_date": data.get("expected_date", ""),
            "tmdb_url": data.get("tmdb_url", ""),
            "status": "waiting",
            "added_at": datetime.now().isoformat(),
            "last_checked": None,
            "found_at": None,
            "sent_at": None
        }
        items.append(item)
        save_watch_this(items)
        logger.info(f"Watch This: added '{title}'")
        return jsonify({"success": True, "item": item})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/watch-this/<item_id>", methods=["DELETE"])
def api_delete_watch_this(item_id):
    try:
        items = load_watch_this()
        items = [i for i in items if i.get("id") != item_id]
        save_watch_this(items)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/watch-this/<item_id>/search", methods=["POST"])
def api_search_watch_this(item_id):
    """Manually trigger immediate search for a Watch This item."""
    try:
        items = load_watch_this()
        item = next((i for i in items if i.get("id") == item_id), None)
        if not item:
            return jsonify({"success": False, "error": "Item not found"})
        from scraper import search_rlsbb
        from scheduler import get_best_live_link
        results = search_rlsbb(item["title"], return_all=True)
        if results:
            best = results[0]
            live_link = get_best_live_link(best.get("links", []))
            if live_link:
                from jdownloader import send_to_jdownloader
                from scheduler import add_to_history
                success = send_to_jdownloader(live_link, package_name=item["title"])
                if success:
                    item["status"] = "sent"
                    item["found_at"] = datetime.now().isoformat()
                    item["sent_at"] = datetime.now().isoformat()
                    item["quality"] = best.get("quality", "unknown")
                    save_watch_this(items)
                    add_to_history("MOVIE: " + item["title"], 0, 0,
                        best.get("quality","unknown"), live_link.get("host",""),
                        item["title"], best.get("file_size_mb", 0), source="oneoff")
                    return jsonify({"success": True, "quality": best.get("quality"), "title": best.get("title")})
        return jsonify({"success": False, "error": "Nothing found on rlsbb"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

# ── Wrestling ──────────────────────────────────────────────────────────────────

@app.route("/api/wrestling/scan", methods=["GET"])
def api_wrestling_scan():
    """Get current wrestling scan results."""
    try:
        from wrestling import load_wrestling_scan, load_wrestling_config
        scan = load_wrestling_scan()
        cfg = load_wrestling_config()
        return jsonify({"scan": scan, "config": cfg})
    except Exception as e:
        return jsonify({"scan": {}, "config": {}, "error": str(e)})

@app.route("/api/wrestling/clear", methods=["POST"])
def api_wrestling_clear():
    """Clear all wrestling scan results."""
    try:
        from wrestling import save_wrestling_scan
        save_wrestling_scan({})
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/wrestling/scan-now", methods=["POST"])
def api_wrestling_scan_now():
    """Force immediate scan of all enabled shows."""
    try:
        import threading
        from wrestling import run_wrestling_scan, run_ppv_scan
        def _scan():
            run_wrestling_scan()
            run_ppv_scan()
        t = threading.Thread(target=_scan)
        t.daemon = True
        t.start()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/wrestling/download", methods=["POST"])
def api_wrestling_download():
    """Send a wrestling result to JDownloader."""
    try:
        from wrestling import load_wrestling_scan, save_wrestling_scan
        from jdownloader import send_to_jdownloader
        from scheduler import add_to_history
        data = request.json
        key = data.get("key", "")
        scan = load_wrestling_scan()
        item = scan.get(key)
        if not item:
            return jsonify({"success": False, "error": f"Item not found: {key}"})
        link = item.get("link", {})
        url = link.get("url", link) if isinstance(link, dict) else link
        if not url:
            return jsonify({"success": False, "error": "No URL in item"})
        success = send_to_jdownloader(url, package_name=item.get("title", key))
        if success:
            item["downloaded"] = True
            item["downloaded_at"] = datetime.now().isoformat()
            scan[key] = item
            save_wrestling_scan(scan)
            try:
                add_to_history(
                    "WRESTLING: " + key.replace("PPV_", ""),
                    0, 0,
                    item.get("quality", "unknown"),
                    link.get("host", "") if isinstance(link, dict) else "",
                    item.get("title", ""),
                    item.get("size_mb", 0),
                    source="wrestling",
                    release_name=item.get("title", "")
                )
            except Exception as he:
                logger.warning(f"Wrestling history failed: {he}")
            # Remove PPV from config list after download
            if key.startswith("PPV_"):
                try:
                    from wrestling import load_wrestling_config, save_wrestling_config
                    ppv_name = key.replace("PPV_", "")
                    cfg = load_wrestling_config()
                    for promo, ppvs in cfg.get("ppvs", {}).items():
                        cfg["ppvs"][promo] = [p for p in ppvs if p.get("name") != ppv_name]
                    save_wrestling_config(cfg)
                    # Also remove from scan
                    del scan[key]
                    save_wrestling_scan(scan)
                except Exception as pe:
                    logger.warning(f"PPV cleanup failed: {pe}")
            return jsonify({"success": True})
        return jsonify({"success": False, "error": "JD send returned False"})
    except Exception as e:
        logger.error(f"Wrestling download error: {e}")
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/wrestling/config", methods=["POST"])
def api_wrestling_config():
    """Save wrestling config (show toggles, threshold, PPVs)."""
    try:
        from wrestling import save_wrestling_config, load_wrestling_config
        data = request.json
        cfg = load_wrestling_config()
        if "shows" in data:
            for show, enabled in data["shows"].items():
                if show in cfg["shows"]:
                    cfg["shows"][show]["enabled"] = enabled
        if "size_threshold_gb" in data:
            cfg["size_threshold_gb"] = data["size_threshold_gb"]
        if "ppvs" in data:
            cfg["ppvs"] = data["ppvs"]
        save_wrestling_config(cfg)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/wrestling/ppv", methods=["POST"])
def api_wrestling_add_ppv():
    """Add a PPV to the list."""
    try:
        from wrestling import load_wrestling_config, save_wrestling_config
        data = request.json
        promotion = data.get("promotion", "WWE")
        name = data.get("name", "").strip()
        expected_date = data.get("expected_date", "")
        if not name or not expected_date:
            return jsonify({"success": False, "error": "Name and date required"})
        cfg = load_wrestling_config()
        cfg["ppvs"].setdefault(promotion, [])
        cfg["ppvs"][promotion].append({"name": name, "expected_date": expected_date, "downloaded": False})
        save_wrestling_config(cfg)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/wrestling/ppv/<promotion>/<int:idx>", methods=["DELETE"])
def api_wrestling_delete_ppv(promotion, idx):
    """Remove a PPV from the list."""
    try:
        from wrestling import load_wrestling_config, save_wrestling_config
        cfg = load_wrestling_config()
        ppvs = cfg["ppvs"].get(promotion, [])
        if 0 <= idx < len(ppvs):
            ppvs.pop(idx)
        cfg["ppvs"][promotion] = ppvs
        save_wrestling_config(cfg)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})
def api_config():
    config = load_config()
    config["myjdownloader"]["password"] = ""
    return jsonify(config)

@app.route("/api/save-config", methods=["POST"])
def api_save_config():
    try:
        new_config = request.json
        existing = load_config()
        # Preserve passwords
        if not new_config["myjdownloader"].get("password"):
            new_config["myjdownloader"]["password"] = existing["myjdownloader"].get("password", "")
        # Preserve persistent fields not part of the settings form
        for field in ["pushover", "weekly_summary_sent", "trakt_access_token",
                      "trakt_refresh_token", "trakt_client_id", "trakt_client_secret",
                      "trakt_created_at", "trakt_expires_in", "trakt_watched_mode"]:
            if field in existing:
                new_config[field] = existing[field]
        save_config(new_config)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/save-schedule", methods=["POST"])
def api_save_schedule():
    try:
        data = request.json
        config = load_config()
        config["global_schedule"]["windows"] = data["windows"]
        save_config(config)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/followed-shows")
def api_followed_shows():
    try:
        from tmdb import get_watchlist
        shows = get_watchlist()
        return jsonify([{"name": s.get("name", s.get("original_name", "")), "slug": str(s.get("id",""))} for s in shows])
    except:
        return jsonify([])

@app.route("/api/episode-progress/<path:show_name>")
def api_episode_progress(show_name):
    """Get current season episode progress for a show."""
    try:
        from tmdb import get_watchlist, get_tmdb_params
        import requests as _req
        from scheduler import load_history, load_show_schedules
        p = get_tmdb_params()
        watchlist = get_watchlist()
        show = next((s for s in watchlist if s.get("name","").lower() == show_name.lower()), None)
        if not show:
            return jsonify({"success": False})
        # Get current season info
        r = _req.get(f"https://api.themoviedb.org/3/tv/{show['id']}",
            params={"api_key": p["api_key"]}, timeout=8)
        data = r.json()
        current_season = data.get("seasons", [])
        # Find latest season with episodes
        latest = None
        for s in reversed(current_season):
            if s.get("episode_count", 0) > 0 and s.get("season_number", 0) > 0:
                latest = s
                break
        if not latest:
            return jsonify({"success": False})
        season_num = latest["season_number"]
        total_eps = latest["episode_count"]
        # Count downloaded episodes this season from history
        history = load_history()
        downloaded = sum(1 for v in history.values()
                        if v.get("show_name","").lower() == show_name.lower()
                        and v.get("season") == season_num)
        return jsonify({
            "success": True,
            "season": season_num,
            "downloaded": downloaded,
            "total": total_eps,
            "label": f"S{season_num:02d}: {downloaded}/{total_eps}"
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/show-schedules")
def api_show_schedules():
    return jsonify(load_show_schedules())

@app.route("/api/test-jd")
def api_test_jd():
    try:
        from jdownloader import test_connection
        return jsonify(test_connection())
    except Exception as e:
        return jsonify({"success": False, "message": str(e)})


@app.route("/static/<path:filename>")
def static_files(filename):
    return app.send_static_file(filename)

@app.route("/api/check-now", methods=["POST"])
def api_check_now():
    try:
        import threading
        from scheduler import process_queue
        t = threading.Thread(target=process_queue)
        t.daemon = True
        t.start()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/check-now-show", methods=["POST"])
def api_check_now_show():
    try:
        import threading
        from scheduler import process_queue_for_show
        data = request.json
        show_name = data.get("show_name", "")
        t = threading.Thread(target=process_queue_for_show, args=(show_name,))
        t.daemon = True
        t.start()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/add-to-history", methods=["POST"])
def api_add_to_history():
    try:
        from scheduler import add_to_history, clear_queue_item
        data = request.json
        show_name = data.get("show_name")
        season = data.get("season")
        episode = data.get("episode")
        add_to_history(show_name, season, episode, "manual", "manual", "")
        clear_queue_item(show_name, season, episode)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/show-config/<path:show_name>")
def api_get_show_config(show_name):
    try:
        from scheduler import get_show_config, load_show_schedules
        cfg = get_show_config(show_name)
        # Fetch network from TMDB if not already stored
        if not cfg.get("network"):
            try:
                schedules = load_show_schedules()
                tmdb_id = schedules.get(show_name, {}).get("tmdb_id")
                if tmdb_id:
                    import requests as _req
                    from tmdb import get_tmdb_params
                    p = get_tmdb_params()
                    r = _req.get(f"https://api.themoviedb.org/3/tv/{tmdb_id}",
                        params={"api_key": p["api_key"]}, timeout=5)
                    networks = r.json().get("networks", [])
                    if networks:
                        cfg["network"] = networks[0]["name"]
                        # Persist network to show_schedules
                        from scheduler import save_show_config
                        save_show_config(show_name, {"network": networks[0]["name"]})
            except Exception:
                pass
        return jsonify(cfg)
    except Exception as e:
        return jsonify({})

@app.route("/api/show-config/<path:show_name>", methods=["POST"])
def api_save_show_config(show_name):
    try:
        from scheduler import save_show_config
        data = request.json
        # Persist network if provided
        save_show_config(show_name, data)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/toggle-pause/<path:show_name>", methods=["POST"])
def api_toggle_pause(show_name):
    try:
        from scheduler import toggle_pause
        paused = toggle_pause(show_name)
        return jsonify({"success": True, "paused": paused})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/skip-episode", methods=["POST"])
def api_skip_episode():
    try:
        from scheduler import skip_episode
        data = request.json
        skip_episode(data["show_name"], data["season"], data["episode"])
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/schedule")
def api_schedule():
    try:
        from datetime import date, timedelta
        import requests as _req
        from tmdb import get_tmdb_params, get_watchlist
        today = date.today()
        p = get_tmdb_params()
        watchlist = get_watchlist()

        # Build date range
        date_range = [today + timedelta(days=i) for i in range(-1, 6)]
        date_strings = {str(d) for d in date_range}

        # Fetch each show once and check against all dates
        shows_by_date = {str(d): [] for d in date_range}

        for show in watchlist:
            show_id = show["id"]
            show_name = show.get("name", show.get("original_name", "Unknown"))
            try:
                r = _req.get(f"https://api.themoviedb.org/3/tv/{show_id}",
                    params={"api_key": p["api_key"]}, timeout=8)
                data = r.json()
                for ep_key in ["next_episode_to_air", "last_episode_to_air"]:
                    ep = data.get(ep_key)
                    if ep and ep.get("air_date") in date_strings:
                        air_date = ep["air_date"]
                        # Avoid duplicates
                        existing = [s for s in shows_by_date[air_date] if s["name"] == show_name]
                        if not existing:
                            shows_by_date[air_date].append({
                                "name": show_name,
                                "season": ep["season_number"],
                                "episode": ep["episode_number"],
                                "air_date": air_date,
                                "search_term": f"{show_name} S{ep['season_number']:02d}E{ep['episode_number']:02d}",
                                "tmdb_id": show_id
                            })
            except Exception:
                pass

        days = []
        for offset, d in enumerate(date_range):
            days.append({
                "date": str(d),
                "label": d.strftime("%A, %d %b"),
                "is_today": offset == 1,
                "is_past": offset == 0,
                "shows": shows_by_date[str(d)]
            })
        return jsonify({"days": days})
    except Exception as e:
        return jsonify({"days": [], "error": str(e)})


@app.route("/api/set-show-status", methods=["POST"])
def api_set_show_status():
    try:
        from scheduler import set_show_status
        data = request.json
        set_show_status(data["show_name"], data["status"])
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/hiatus-shows")
def api_hiatus_shows():
    try:
        from scheduler import load_show_schedules
        schedules = load_show_schedules()
        hiatus = [{"name": name, "hiatus_since": cfg.get("hiatus_since", ""), "cfg": cfg} for name, cfg in schedules.items() if cfg.get("status") == "hiatus"]
        return jsonify(hiatus)
    except Exception as e:
        return jsonify([])



@app.route("/api/health")
def api_health():
    try:
        from jdownloader import get_jd_device
        from scheduler import load_history
        import os
        # JDownloader check
        try:
            device = get_jd_device(retries=1)
            jd_ok = device is not None
        except:
            jd_ok = False
        # Last download
        history = load_history()
        last_download = None
        if history:
            dates = [v.get("downloaded_at","") for v in history.values() if v.get("downloaded_at")]
            if dates:
                last_download = max(dates)
        # Rapidgator status via Real-Debrid
        rg_up = None
        try:
            from real_debrid import is_rapidgator_up
            rg_up = is_rapidgator_up()
        except:
            pass
        return jsonify({
            "jd_connected": jd_ok,
            "last_download": last_download,
            "rapidgator_up": rg_up
        })
    except Exception as e:
        return jsonify({"jd_connected": False, "last_download": None, "rapidgator_up": None, "error": str(e)})

@app.route("/api/stats")
def api_stats():
    try:
        from scheduler import load_history
        from datetime import datetime, timedelta
        history = load_history()
        now = datetime.now()
        # Week resets on Monday
        days_since_monday = now.weekday()
        last_monday = (now - timedelta(days=days_since_monday)).replace(hour=0, minute=0, second=0, microsecond=0)
        # Month resets on 1st
        first_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        week_items = [v for v in history.values() if v.get("downloaded_at","") >= last_monday.isoformat()]
        month_items = [v for v in history.values() if v.get("downloaded_at","") >= first_of_month.isoformat()]
        this_week = len(week_items)
        this_month = len(month_items)
        week_gb = round(sum(v.get("file_size_mb", 0) for v in week_items) / 1024, 1)
        month_gb = round(sum(v.get("file_size_mb", 0) for v in month_items) / 1024, 1)
        return jsonify({"this_week": this_week, "this_month": this_month, "week_gb": week_gb, "month_gb": month_gb})
    except Exception as e:
        return jsonify({"this_week": 0, "this_month": 0, "week_gb": 0, "month_gb": 0})


@app.route("/api/redownload", methods=["POST"])
def api_redownload():
    try:
        from scheduler import add_to_queue, load_history, save_history, load_queue, save_queue
        data = request.json
        show_name = data.get("show_name")
        season = data.get("season")
        episode = data.get("episode")
        # Remove from history so it can be re-queued
        history = load_history()
        key = f"{show_name}_S{season:02d}E{episode:02d}"
        if key in history:
            del history[key]
            save_history(history)
        # Add back to queue
        search_term = f"{show_name} S{season:02d}E{episode:02d}"
        from datetime import date, datetime
        queue_key = add_to_queue(show_name, season, episode, search_term, str(date.today()))
        # Override visible_from to now so it appears in main queue immediately
        if queue_key:
            queue = load_queue()
            if queue_key in queue:
                queue[queue_key]["visible_from"] = datetime.now().isoformat()
                queue[queue_key]["air_time_cleared"] = True
                save_queue(queue)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/sync-show", methods=["POST"])
def api_sync_show():
    try:
        from scheduler import add_to_queue
        data = request.json
        show_name = data.get("show_name")
        season = data.get("season")
        episode = data.get("episode")
        air_date = data.get("air_date", "")
        search_term = f"{show_name} S{season:02d}E{episode:02d}"
        key = add_to_queue(show_name, season, episode, search_term, air_date)
        if key:
            return jsonify({"success": True})
        else:
            return jsonify({"success": False, "error": "Already in history"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/reschedule-sync", methods=["POST"])
def api_reschedule_sync():
    try:
        from scheduler import reschedule_auto_sync
        reschedule_auto_sync()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/upload-wallpaper", methods=["POST"])
def api_upload_wallpaper():
    try:
        import base64, os
        data = request.json
        mode = data.get("mode")  # "dark" or "light"
        image_data = data.get("image")  # base64 data URL
        if mode not in ("dark", "light") or not image_data:
            return jsonify({"success": False, "error": "Invalid data"})
        # Save as static file
        ext = "jpg"
        if "image/png" in image_data:
            ext = "png"
        elif "image/webp" in image_data:
            ext = "webp"
        # Strip data URL prefix
        if "," in image_data:
            image_data = image_data.split(",")[1]
        path = f"static/wallpaper-{mode}.{ext}"
        # Remove old wallpapers for this mode
        for old_ext in ["jpg", "png", "webp", "jpeg"]:
            old_path = f"static/wallpaper-{mode}.{old_ext}"
            if os.path.exists(old_path) and old_path != path:
                os.remove(old_path)
        with open(path, "wb") as f:
            f.write(base64.b64decode(image_data))
        return jsonify({"success": True, "url": f"/static/wallpaper-{mode}.{ext}"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/clear-wallpaper", methods=["POST"])
def api_clear_wallpaper():
    try:
        import os
        data = request.json
        mode = data.get("mode")
        for ext in ["jpg", "png", "webp", "jpeg"]:
            path = f"static/wallpaper-{mode}.{ext}"
            if os.path.exists(path):
                os.remove(path)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/wallpapers")
def api_wallpapers():
    import os
    result = {}
    for mode in ["dark", "light"]:
        for ext in ["jpg", "png", "webp", "jpeg"]:
            path = f"static/wallpaper-{mode}.{ext}"
            if os.path.exists(path):
                result[mode] = f"/static/wallpaper-{mode}.{ext}"
                break
    return jsonify(result)


@app.route("/api/test-notification", methods=["POST"])
def api_test_notification():
    try:
        from notifications import notify
        notify("DDLBot Test", 1, 1, "1080p", "rapidgator")
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/predicted-hours")
def api_predicted_hours():
    try:
        from scheduler import get_predicted_hours, load_queue
        queue = load_queue()
        predictions = {}
        for key, item in queue.items():
            show = item.get("show_name", "")
            if show and show not in predictions:
                p = get_predicted_hours(show)
                if p is not None:
                    predictions[show] = p
        return jsonify(predictions)
    except Exception as e:
        return jsonify({})


@app.route("/api/activity")
def api_activity():
    try:
        from scheduler import load_history, load_queue
        from datetime import datetime
        events = []

        # Recent downloads from history (last 7 days) - ALL sources
        history = load_history()
        now = datetime.now()
        for v in history.values():
            if not v.get("downloaded_at"):
                continue
            dt = datetime.fromisoformat(v["downloaded_at"])
            age_hours = (now - dt).total_seconds() / 3600
            if age_hours > 168:  # 7 days
                continue
            show = v.get("show_name", "")
            s, e = v.get("season", 0), v.get("episode", 0)
            quality = v.get("quality", "")
            release = v.get("release_name", "")
            source = v.get("source", "auto")
            size_mb = v.get("file_size_mb", 0)
            size_str = f"{round(size_mb/1024, 2)}GB" if size_mb and size_mb > 1024 else (f"{int(size_mb)}MB" if size_mb else "")

            # Source badge
            if source == "saved_version":
                source_badge = "&#9733; Saved"
            elif source == "oneoff":
                source_badge = "&#9883; One-Off"
            elif source == "torrent":
                source_badge = "&#9883; Torrent"
            else:
                source_badge = "&#10003; Auto"

            if show.startswith("ONEOFF:") or show.startswith("MOVIE:"):
                label = show.replace("ONEOFF: ", "").replace("MOVIE: ", "")
            else:
                label = f"{show} S{s:02d}E{e:02d}"

            detail_parts = [p for p in [quality, size_str, source_badge] if p]
            detail = " &bull; ".join(detail_parts)
            if release and release != label:
                detail += f'<div style="font-size:10px;color:#2a3d5a;font-family:monospace;margin-top:1px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{release}</div>'

            events.append({"type": "sent", "label": label, "time": v["downloaded_at"], "detail": detail})

        # Current queue status
        queue = load_queue()
        for item in queue.values():
            status = item.get("status", "")
            show = item.get("show_name", "")
            s, e = item.get("season", 0), item.get("episode", 0)
            label = f"{show} S{s:02d}E{e:02d}"
            added = item.get("added_at", "")
            if status in ("searching", "waiting", "not_found"):
                events.append({"type": status, "label": label, "time": added, "detail": ""})
            elif status == "expired":
                events.append({"type": "expired", "label": label, "time": added, "detail": ""})

        # Sort by time descending
        events.sort(key=lambda x: x.get("time", ""), reverse=True)
        return jsonify(events[:15])
    except Exception as e:
        return jsonify([])


@app.route("/api/download-now", methods=["POST"])
def api_download_now():
    try:
        from scraper import search_rlsbb
        from jdownloader import send_to_jdownloader
        from scheduler import add_to_history, load_queue, save_queue
        data = request.json
        show_name = data.get("show_name")
        season = data.get("season")
        episode = data.get("episode")
        search_term = f"{show_name} S{season:02d}E{episode:02d}"
        results = search_rlsbb(search_term)
        if not results:
            return jsonify({"success": False, "error": "Nothing found on rlsbb"})
        best = results[0]
        link = best["links"][0]["url"] if best.get("links") else None
        if not link:
            return jsonify({"success": False, "error": "No download links"})
        success = send_to_jdownloader(link, show_name=show_name,
                                      episode_info=f"S{season:02d}E{episode:02d}")
        if success:
            # Mark as sent in queue
            queue = load_queue()
            key = f"{show_name}_S{season:02d}E{episode:02d}"
            if key in queue:
                queue[key]["status"] = "sent"
                queue[key]["quality_found"] = best["quality"]
                queue[key]["host_used"] = best["links"][0]["host"]
                save_queue(queue)
            add_to_history(show_name, season, episode, best["quality"],
                          best["links"][0]["host"], search_term, best.get("file_size_mb", 0))
        return jsonify({"success": success, "quality": best["quality"]})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/show-stats")
def api_show_stats():
    try:
        from scheduler import load_history
        history = load_history()
        stats = {}
        for v in history.values():
            show = v.get("show_name","")
            if not show or show.startswith("ONEOFF:") or show.startswith("MOVIE:"):
                continue
            if show not in stats:
                stats[show] = {"episodes": 0, "total_mb": 0, "qualities": {}, "hours_list": [], "dates": []}
            stats[show]["episodes"] += 1
            stats[show]["total_mb"] += v.get("file_size_mb", 0)
            q = v.get("quality","unknown")
            stats[show]["qualities"][q] = stats[show]["qualities"].get(q, 0) + 1
            if v.get("hours_to_appear") is not None:
                stats[show]["hours_list"].append(v["hours_to_appear"])
            if v.get("downloaded_at"):
                stats[show]["dates"].append(v["downloaded_at"][:10])
        # Compute averages
        result = []
        for show, s in sorted(stats.items(), key=lambda x: -x[1]["episodes"]):
            avg_hours = round(sum(s["hours_list"]) / len(s["hours_list"]), 1) if s["hours_list"] else None
            top_quality = max(s["qualities"], key=s["qualities"].get) if s["qualities"] else "unknown"
            result.append({
                "show": show,
                "episodes": s["episodes"],
                "total_gb": round(s["total_mb"] / 1024, 2),
                "top_quality": top_quality,
                "avg_hours": avg_hours
            })
        return jsonify(result)
    except Exception as e:
        return jsonify([])



@app.route("/api/queue-templates", methods=["GET"])
def api_get_templates():
    try:
        config = load_config()
        return jsonify(config.get("queue_templates", []))
    except Exception as e:
        return jsonify([])

@app.route("/api/queue-templates", methods=["POST"])
def api_save_template():
    try:
        data = request.json
        config = load_config()
        templates = config.get("queue_templates", [])
        # Check for duplicate name
        templates = [t for t in templates if t.get("name") != data.get("name")]
        templates.append(data)
        config["queue_templates"] = templates
        save_config(config)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/queue-templates/<name>", methods=["DELETE"])
def api_delete_template(name):
    try:
        config = load_config()
        templates = [t for t in config.get("queue_templates", []) if t.get("name") != name]
        config["queue_templates"] = templates
        save_config(config)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/apply-template", methods=["POST"])
def api_apply_template():
    try:
        data = request.json
        show_name = data.get("show_name")
        template = data.get("template")
        from scheduler import load_show_schedules, save_show_schedules
        schedules = load_show_schedules()
        schedules.setdefault(show_name, {})
        # Apply template fields
        for field in ["quality", "pref_group_1", "pref_group_2", "pref_group_3", "group_window_hours", "fallback_wait_minutes"]:
            if field in template:
                schedules[show_name][field] = template[field]
        save_show_schedules(schedules)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/search-analytics")
def api_search_analytics():
    """Return search success/failure analytics per show."""
    try:
        from scheduler import load_queue, load_history
        from datetime import datetime, timedelta
        history = load_history()
        queue = load_queue()

        stats = {}

        # Count successful downloads per show
        for v in history.values():
            show = v.get("show_name","")
            if not show or show.startswith("ONEOFF:") or show.startswith("MOVIE:"):
                continue
            if show not in stats:
                stats[show] = {"success": 0, "expired": 0, "avg_attempts": [], "hours_list": []}
            stats[show]["success"] += 1
            if v.get("hours_to_appear") is not None:
                stats[show]["hours_list"].append(v["hours_to_appear"])

        # Count expired (failed) episodes per show
        for item in queue.values():
            show = item.get("show_name","")
            if not show:
                continue
            if show not in stats:
                stats[show] = {"success": 0, "expired": 0, "avg_attempts": [], "hours_list": []}
            if item.get("status") == "expired":
                stats[show]["expired"] += 1

        result = []
        for show, s in sorted(stats.items(), key=lambda x: -(x[1]["success"] + x[1]["expired"])):
            total = s["success"] + s["expired"]
            success_rate = round(s["success"] / total * 100) if total > 0 else 0
            avg_hours = round(sum(s["hours_list"]) / len(s["hours_list"]), 1) if s["hours_list"] else None
            result.append({
                "show": show,
                "success": s["success"],
                "expired": s["expired"],
                "success_rate": success_rate,
                "avg_hours": avg_hours
            })
        return jsonify(result)
    except Exception as e:
        return jsonify([])

@app.route("/api/health-history", methods=["GET"])
def api_health_history():
    """Return uptime log entries."""
    try:
        import json, os
        path = "data/health_history.json"
        if not os.path.exists(path):
            return jsonify([])
        with open(path) as f:
            return jsonify(json.load(f))
    except:
        return jsonify([])

@app.route("/api/health-history", methods=["POST"])
def api_record_health():
    """Record a health ping."""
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
        # Keep last 2000 entries
        history = history[-2000:]
        with open(path, "w") as f:
            json.dump(history, f)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False})


@app.route("/api/tmdb-poster/<path:show_name>")
def api_tmdb_poster(show_name):
    """Fetch show poster URL from TMDB."""
    try:
        import requests as req
        config = load_config()
        api_key = config.get("tmdb_api_key", "")
        if not api_key:
            return jsonify({"poster": None})
        # Check cache first
        cache_path = f"data/tmdb_cache.json"
        try:
            with open(cache_path) as f:
                import json
                cache = json.load(f)
        except:
            cache = {}
        if show_name in cache:
            return jsonify({"poster": cache[show_name]})
        # Search TMDB
        r = req.get(f"https://api.themoviedb.org/3/search/tv",
            params={"api_key": api_key, "query": show_name}, timeout=10)
        results = r.json().get("results", [])
        poster = None
        if results and results[0].get("poster_path"):
            poster = f"https://image.tmdb.org/t/p/w185{results[0]['poster_path']}"
        # Cache result
        cache[show_name] = poster
        with open(cache_path, "w") as f:
            import json
            json.dump(cache, f)
        return jsonify({"poster": poster})
    except Exception as e:
        return jsonify({"poster": None})

@app.route("/api/tmdb-key", methods=["POST"])
def api_save_tmdb_key():
    try:
        data = request.json
        config = load_config()
        config["tmdb_api_key"] = data.get("key", "").strip()
        save_config(config)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/static/sw.js")
def serve_sw():
    from flask import send_from_directory, make_response
    response = make_response(send_from_directory("static", "sw.js"))
    response.headers["Content-Type"] = "application/javascript"
    response.headers["Service-Worker-Allowed"] = "/"
    return response


@app.route("/api/speed-history")
def api_speed_history():
    try:
        import json, os
        path = "data/jd_speed_history.json"
        if not os.path.exists(path):
            return jsonify([])
        with open(path) as f:
            return jsonify(json.load(f))
    except:
        return jsonify([])


@app.route("/voice/sync")
def voice_sync():
    try:
        from tmdb import get_shows_for_date as tmdb_get_shows
        from scheduler import add_to_queue
        from datetime import date
        shows = tmdb_get_shows(date.today())
        added = 0
        for show in shows:
            key = add_to_queue(show["name"], show["season"], show["episode"],
                              show["search_term"], str(__import__("datetime").date.today()))
            if key:
                added += 1
        if added == 0:
            return "Nothing new to queue today.", 200, {"Content-Type": "text/plain"}
        return f"Synced. Added {added} episode{'s' if added != 1 else ''} to the queue.", 200, {"Content-Type": "text/plain"}
    except Exception as e:
        return "Sync failed. Check DDLBot.", 200, {"Content-Type": "text/plain"}

@app.route("/voice/status")
def voice_status():
    try:
        from scheduler import load_queue, load_history
        from datetime import datetime
        queue = load_queue()
        items = list(queue.values())
        searching = sum(1 for i in items if i.get("status") in ("searching", "waiting"))
        sent_today = sum(1 for i in items if i.get("status") == "sent")
        history = load_history()
        last = ""
        if history:
            dates = [v.get("downloaded_at","") for v in history.values() if v.get("downloaded_at")]
            if dates:
                latest = max(dates)
                hours = int((datetime.now() - datetime.fromisoformat(latest)).total_seconds() / 3600)
                if hours < 1:
                    last = "Last download was less than an hour ago."
                elif hours < 24:
                    last = f"Last download was {hours} hour{'s' if hours != 1 else ''} ago."
                else:
                    last = f"Last download was {hours // 24} day{'s' if hours // 24 != 1 else ''} ago."
        parts = []
        if searching > 0:
            parts.append(f"{searching} episode{'s' if searching != 1 else ''} searching")
        if sent_today > 0:
            parts.append(f"{sent_today} sent today")
        if not parts:
            parts.append("Queue is empty")
        summary = ". ".join(parts) + ". " + last
        return summary.strip(), 200, {"Content-Type": "text/plain"}
    except Exception as e:
        return "Could not get status. Check DDLBot.", 200, {"Content-Type": "text/plain"}

@app.route("/voice/check")
def voice_check():
    try:
        import threading
        from scheduler import process_queue
        t = threading.Thread(target=process_queue)
        t.daemon = True
        t.start()
        return "Checking for new episodes now.", 200, {"Content-Type": "text/plain"}
    except Exception as e:
        return "Check failed. DDLBot may be busy.", 200, {"Content-Type": "text/plain"}

@app.route("/voice/queue")
def voice_queue():
    try:
        from scheduler import load_queue
        queue = load_queue()
        active = [i for i in queue.values() if i.get("status") in ("searching","waiting")]
        if not active:
            return "Nothing currently in the queue.", 200, {"Content-Type": "text/plain"}
        names = [f"{i['show_name']} Season {i['season']} Episode {i['episode']}" for i in active[:5]]
        result = f"{len(active)} episode{'s' if len(active) != 1 else ''} in queue. " + ". ".join(names)
        if len(active) > 5:
            result += f". And {len(active)-5} more."
        return result, 200, {"Content-Type": "text/plain"}
    except Exception as e:
        return "Could not read queue.", 200, {"Content-Type": "text/plain"}


@app.route("/api/backup-now", methods=["POST"])
def api_backup_now():
    try:
        from scheduler import backup_to_icloud
        import threading
        t = threading.Thread(target=backup_to_icloud)
        t.daemon = True
        t.start()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/reputation-feed")
def api_reputation_feed():
    try:
        from scheduler import load_reputation_feed
        return jsonify(load_reputation_feed())
    except Exception as e:
        return jsonify([])


@app.route("/api/group-reliability")
def api_group_reliability():
    try:
        import json, os
        path = "data/group_reliability.json"
        if not os.path.exists(path):
            return jsonify({})
        with open(path) as f:
            return jsonify(json.load(f))
    except:
        return jsonify({})


@app.route("/api/tmdb-watchlist")
def api_tmdb_watchlist():
    """Get current TMDB watchlist."""
    try:
        from tmdb import get_watchlist
        shows = get_watchlist()
        return jsonify([{"id": s["id"], "name": s.get("name",""), "poster": s.get("poster_path","")} for s in shows])
    except Exception as e:
        return jsonify([])


@app.route("/api/smart-hiatus-scan", methods=["POST"])
def api_smart_hiatus_scan():
    """Scan all active shows and move to hiatus if no recent/upcoming episodes."""
    try:
        from tmdb import get_watchlist, get_tmdb_params
        from scheduler import load_show_schedules, save_show_schedules
        from datetime import datetime, timedelta
        import requests as req

        p = get_tmdb_params()
        schedules = load_show_schedules()
        watchlist = get_watchlist()
        today = datetime.now().date()
        cutoff_past = str(today - timedelta(days=30))
        cutoff_future = str(today + timedelta(days=60))

        moved_to_hiatus = []
        already_hiatus = []
        still_active = []

        for show in watchlist:
            show_name = show.get("name", show.get("original_name", ""))
            show_id = show.get("id")
            cfg = schedules.get(show_name, {})

            # Skip if already on hiatus or ended
            if cfg.get("status") in ("hiatus", "ended"):
                already_hiatus.append(show_name)
                continue

            try:
                r = req.get(f"https://api.themoviedb.org/3/tv/{show_id}",
                    params={"api_key": p["api_key"]}, timeout=10)
                data = r.json()

                last_ep = data.get("last_episode_to_air", {})
                next_ep = data.get("next_episode_to_air")
                last_air = last_ep.get("air_date", "") if last_ep else ""
                next_air = next_ep.get("air_date", "") if next_ep else ""

                has_recent = last_air >= cutoff_past
                has_upcoming = next_air and next_air <= cutoff_future

                if has_recent or has_upcoming:
                    still_active.append(show_name)
                else:
                    # Move to hiatus
                    schedules.setdefault(show_name, {})
                    schedules[show_name]["status"] = "hiatus"
                    schedules[show_name]["hiatus_since"] = datetime.now().isoformat()
                    moved_to_hiatus.append(show_name)

            except Exception as e:
                still_active.append(show_name)

        save_show_schedules(schedules)
        return jsonify({
            "success": True,
            "moved": moved_to_hiatus,
            "active": still_active,
            "already_hiatus": already_hiatus
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})



@app.route("/api/hiatus-last-aired")
def api_hiatus_last_aired():
    """Get last aired dates from TMDB for all hiatus shows."""
    try:
        from tmdb import get_watchlist, get_tmdb_params
        from scheduler import load_show_schedules
        import requests as req
        p = get_tmdb_params()
        schedules = load_show_schedules()
        watchlist = get_watchlist()
        result = {}
        for show in watchlist:
            show_name = show.get("name", "")
            if schedules.get(show_name, {}).get("status") != "hiatus":
                continue
            try:
                # Use TMDB ID override if set
                show_cfg = schedules.get(show_name, {})
                tmdb_id = show_cfg.get("tmdb_id_override") or show["id"]
                r = req.get(f"https://api.themoviedb.org/3/tv/{tmdb_id}",
                    params={"api_key": p["api_key"]}, timeout=10)
                data = r.json()
                last_ep = data.get("last_episode_to_air", {})
                last_air = last_ep.get("air_date") if last_ep else None
                result[show_name] = last_air
            except Exception:
                result[show_name] = None
        return jsonify(result)
    except Exception as e:
        return jsonify({})


@app.route("/api/xrel-check", methods=["POST"])
def api_xrel_check():
    """Manually trigger an xREL check for all queued episodes."""
    try:
        import threading
        from scheduler import check_xrel_triggers
        t = threading.Thread(target=check_xrel_triggers)
        t.daemon = True
        t.start()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/xrel-profile/<path:show_name>")
def api_xrel_profile(show_name):
    """Get xREL release profile for a specific show."""
    try:
        from xrel import get_show_xrel_profile
        profile = get_show_xrel_profile(show_name, episodes=3)
        if not profile:
            return jsonify({"error": "No data found"})

        # Save to show config
        from scheduler import load_show_schedules, save_show_schedules, set_show_status
        from datetime import datetime
        schedules = load_show_schedules()
        if show_name not in schedules:
            schedules[show_name] = {}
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
            schedules[show_name]["air_hour_is_local"] = True  # Israel local time from xREL
        # Always overwrite top groups with xREL-discovered groups
        top_groups = sorted(profile["groups"].keys(),
            key=lambda g: profile["groups"][g]["count"], reverse=True)[:3]
        for i, g in enumerate(top_groups, 1):
            schedules[show_name][f"pref_group_{i}"] = g
        # Clear unused group slots
        for i in range(len(top_groups) + 1, 4):
            schedules[show_name].pop(f"pref_group_{i}", None)
        save_show_schedules(schedules)

        return jsonify(profile)
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route("/api/xrel-scan-all", methods=["POST"])
def api_xrel_scan_all():
    """Scan xREL for all active shows and update air hour profiles."""
    try:
        import threading, json, os
        from scheduler import scan_xrel_profiles
        # Clear previous status
        with open("data/xrel_scan_status.json", "w") as sf:
            json.dump({"status": "running"}, sf)
        t = threading.Thread(target=scan_xrel_profiles)
        t.daemon = True
        t.start()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/xrel-scan-status")
def api_xrel_scan_status():
    try:
        import json, os
        path = "data/xrel_scan_status.json"
        if not os.path.exists(path):
            return jsonify({"status": "idle"})
        with open(path) as f:
            return jsonify(json.load(f))
    except:
        return jsonify({"status": "idle"})


@app.route("/api/show-health-check")
def api_show_health_check():
    """Check all active shows for potential issues."""
    try:
        from tmdb import get_watchlist
        from scheduler import load_show_schedules
        from datetime import datetime

        watchlist = get_watchlist()
        schedules = load_show_schedules()
        issues = []

        for show in watchlist:
            name = show.get("name", "")
            cfg = schedules.get(name, {})

            if cfg.get("status") in ("hiatus", "ended"):
                continue

            show_issues = []
            has_profile = bool(cfg.get("xrel_profile"))
            has_air_hour = cfg.get("air_hour") is not None
            has_groups = bool(cfg.get("pref_group_1"))

            # No xREL profile AND missing air hour or groups
            if not has_profile and (not has_air_hour or not has_groups):
                show_issues.append({"type": "warning", "msg": "No xREL profile and missing timing/groups - run Scan xREL Now"})

            # No air hour set (regardless of profile)
            if not has_air_hour:
                show_issues.append({"type": "warning", "msg": "No air time set - searching from midnight"})

            # No release groups set (regardless of profile)
            if not has_groups:
                show_issues.append({"type": "warning", "msg": "No preferred release groups set"})

            # xREL profile is stale (>30 days)
            xrel = cfg.get("xrel_profile", {})
            if xrel.get("scanned_at"):
                days_old = (datetime.now() - datetime.fromisoformat(xrel["scanned_at"])).days
                if days_old > 30:
                    show_issues.append({"type": "info", "msg": f"xREL profile is {days_old} days old - consider rescanning"})

            # Quality not explicitly set
            if not cfg.get("quality") or cfg.get("quality") == "global":
                show_issues.append({"type": "info", "msg": "Using global quality setting"})

            if show_issues:
                issues.append({
                    "show": name,
                    "poster": show.get("poster_path", ""),
                    "issues": show_issues
                })

        # Sort: warnings first, then info
        issues.sort(key=lambda x: 0 if any(i["type"] == "warning" for i in x["issues"]) else 1)
        return jsonify({"issues": issues, "total": len(issues)})
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/rbb-status")
def api_rbb_status():
    try:
        import json, os
        path = "data/rbb_tracker.json"
        if not os.path.exists(path):
            return jsonify({})
        with open(path) as f:
            return jsonify(json.load(f))
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/rbb-shows", methods=["GET"])
def api_rbb_shows():
    try:
        from rbb_tracker import load_rbb_shows
        return jsonify(load_rbb_shows())
    except Exception as e:
        return jsonify({"error": str(e)})

@app.route("/api/rbb-shows", methods=["POST"])
def api_save_rbb_shows():
    try:
        from rbb_tracker import save_rbb_shows
        data = request.json
        save_rbb_shows(data)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/rbb-shows/<path:show_name>", methods=["DELETE"])
def api_delete_rbb_show(show_name):
    try:
        from rbb_tracker import load_rbb_shows, save_rbb_shows
        shows = load_rbb_shows()
        shows.pop(show_name, None)
        save_rbb_shows(shows)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/rbb-trigger", methods=["POST"])
def api_rbb_trigger():
    """Manually trigger an immediate RBB search."""
    try:
        from rbb_tracker import manual_rbb_search
        data = request.json
        result = manual_rbb_search(
            data.get("show_name", ""),
            int(data.get("season", 0)),
            int(data.get("episode", 0))
        )
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/trakt-watched", methods=["POST"])
def api_trakt_watched():
    """Mark an episode as watched on Trakt and save flag to history."""
    try:
        from trakt import mark_watched
        data = request.get_json()
        show_name = data.get("show_name", "")
        season = int(data.get("season", 0))
        episode = int(data.get("episode", 0))
        tmdb_id = data.get("tmdb_id")
        success = mark_watched(show_name, season, episode, tmdb_id=tmdb_id)
        if success:
            # Save trakt_watched flag to history.json
            try:
                import json as _json
                history_path = "data/history.json"
                with open(history_path) as _f: history = _json.load(_f)
                key = f"{show_name}_S{season:02d}E{episode:02d}"
                if key not in history:
                    key = next((k for k in history if show_name.lower() in k.lower()
                               and f"S{season:02d}E{episode:02d}" in k), None)
                if key and key in history:
                    history[key]["trakt_watched"] = True
                    with open(history_path, "w") as _f: _json.dump(history, _f, indent=2)
            except Exception as he:
                logger.warning(f"Could not save trakt_watched flag: {he}")
        return jsonify({"success": success})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/trakt-mode", methods=["POST"])
def api_trakt_mode():
    """Save Trakt watched mode (manual/auto)."""
    try:
        data = request.get_json()
        mode = data.get("mode", "manual")
        config = load_config()
        config["trakt_watched_mode"] = mode
        save_config(config)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/trakt-status")
def api_trakt_status():
    """Return Trakt connection status."""
    try:
        from trakt import trakt_status
        return jsonify(trakt_status())
    except Exception as e:
        return jsonify({"connected": False, "error": str(e)})


@app.route("/api/xrel-status")
def api_xrel_status():
    """Check xREL availability — green=ok, yellow=rate limited, red=down."""
    try:
        import requests as _req
        r = _req.get("https://api.xrel.to/v2/release/latest.json",
                     timeout=8, headers={"User-Agent": "DDLBot/1.0"})
        if r.status_code == 200:
            return jsonify({"status": "ok"})
        elif r.status_code == 429:
            return jsonify({"status": "rate_limited"})
        else:
            return jsonify({"status": "error", "code": r.status_code})
    except Exception as e:
        return jsonify({"status": "down", "error": str(e)})


@app.route("/api/userhd-status")
def api_userhd_status():
    """Check if UserHD is mounted."""
    try:
        from rbb_tracker import is_userhd_mounted
        return jsonify({"mounted": is_userhd_mounted()})
    except:
        return jsonify({"mounted": False})

@app.route("/api/error-log")
def api_error_log():
    """Return recent errors and warnings from the log file."""
    try:
        import re
        log_path = "logs/ddlbot.log"
        errors = []
        with open(log_path) as f:
            lines = f.readlines()
        for line in lines[-2000:]:
            if "[ERROR]" in line or "[WARNING]" in line:
                errors.append(line.strip())
        return jsonify({"errors": errors[-50:]})  # Last 50 errors/warnings
    except Exception as e:
        return jsonify({"errors": [], "error": str(e)})

@app.route("/api/enhanced-stats")
def api_enhanced_stats():
    """Enhanced stats: top groups, quality distribution, avg time per show."""
    try:
        history = load_history()
        items = list(history.values())

        # Quality distribution
        quality_counts = {}
        for item in items:
            q = item.get("quality", "unknown")
            quality_counts[q] = quality_counts.get(q, 0) + 1

        # Top release groups from release_name
        group_counts = {}
        for item in items:
            rn = item.get("release_name", "")
            if rn and "-" in rn:
                group = rn.split("-")[-1].split(".")[0].upper()
                if group and len(group) < 20:
                    group_counts[group] = group_counts.get(group, 0) + 1

        top_groups = sorted(group_counts.items(), key=lambda x: x[1], reverse=True)[:10]

        # Average hours to appear per show
        show_times = {}
        for item in items:
            sn = item.get("show_name", "")
            h = item.get("hours_to_appear")
            if sn and h is not None:
                if sn not in show_times:
                    show_times[sn] = []
                show_times[sn].append(h)

        avg_times = {sn: round(sum(v)/len(v), 1) for sn, v in show_times.items() if v}
        slowest = sorted(avg_times.items(), key=lambda x: x[1], reverse=True)[:5]
        fastest = sorted(avg_times.items(), key=lambda x: x[1])[:5]

        # Downloads per day of week
        from datetime import datetime
        dow_counts = {i: 0 for i in range(7)}
        for item in items:
            dt = item.get("downloaded_at", "")
            if dt:
                try:
                    dow_counts[datetime.fromisoformat(dt).weekday()] += 1
                except:
                    pass

        dow_labels = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
        dow_data = [{"day": dow_labels[i], "count": dow_counts[i]} for i in range(7)]

        return jsonify({
            "quality_distribution": quality_counts,
            "top_groups": [{"group": g, "count": c} for g, c in top_groups],
            "slowest_shows": [{"show": s, "avg_hours": h} for s, h in slowest],
            "fastest_shows": [{"show": s, "avg_hours": h} for s, h in fastest],
            "downloads_by_day": dow_data,
            "total_downloads": len(items)
        })
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/jackett-search")
def api_jackett_search():
    """Search via Jackett — TorrentLeech by default, all indexers if requested."""
    try:
        from jackett import search_jackett
        query = request.args.get("q", "")
        indexer = request.args.get("indexer", "torrentleech")
        if not query:
            return jsonify({"results": []})
        results = search_jackett(query, indexer=indexer)
        return jsonify({"results": results})
    except Exception as e:
        return jsonify({"results": [], "error": str(e)})

@app.route("/api/torrent-search")
def api_torrent_search():
    """Search EZTV for torrents, auto-looking up IMDB ID via TMDB."""
    try:
        from torrent import search_eztv
        from tmdb import get_tmdb_params
        import requests as req, re

        query = request.args.get("q", "")
        if not query:
            return jsonify({"results": []})

        # Try to extract show name from query (e.g. "The Rookie S08E16" -> "The Rookie")
        imdb_id = None
        show_match = re.match(r'^(.+?)\s+[Ss]\\d{2}[Ee]\\d{2}', query)
        show_name = show_match.group(1).strip() if show_match else query.strip()

        # Look up IMDB ID via TMDB watchlist first, then search
        try:
            p = get_tmdb_params()
            from tmdb import get_watchlist
            watchlist = get_watchlist()
            tmdb_id = None
            # Check watchlist first for exact match
            for show in watchlist:
                if show.get("name","").lower() == show_name.lower():
                    tmdb_id = show.get("id")
                    break
            # Fall back to search
            if not tmdb_id:
                r = req.get("https://api.themoviedb.org/3/search/tv",
                    params={"api_key": p["api_key"], "query": show_name}, timeout=8)
                results_tmdb = r.json().get("results", [])
                if results_tmdb:
                    tmdb_id = results_tmdb[0]["id"]
            if tmdb_id:
                ext_ids = req.get(f"https://api.themoviedb.org/3/tv/{tmdb_id}/external_ids",
                    params={"api_key": p["api_key"]}, timeout=8)
                imdb_id = ext_ids.json().get("imdb_id", "")
        except Exception:
            pass

        logger.info(f"Torrent search: query='{query}' show='{show_name}' imdb={imdb_id}")
        results = search_eztv(query, imdb_id=imdb_id or None, limit=30)
        logger.info(f"Torrent search results: {len(results)} for imdb={imdb_id}")
        return jsonify({"results": results, "imdb_id": imdb_id, "show_name": show_name})
    except Exception as e:
        return jsonify({"results": [], "error": str(e)})

@app.route("/api/torrent-send", methods=["POST"])
def api_torrent_send():
    """Send magnet link to qBittorrent."""
    try:
        from torrent import send_to_qbittorrent
        from scraper import detect_quality
        data = request.json
        magnet = data.get("magnet", "")
        name = data.get("name", "")
        size_mb = data.get("size_mb", 0)
        save_path = data.get("save_path", "/Users/YOUR_USERNAME/Downloads")
        if not magnet:
            return jsonify({"success": False, "error": "No magnet link provided"})
        result = send_to_qbittorrent(magnet, save_path=save_path, name=name)
        if result.get("success"):
            try:
                from scheduler import add_to_history
                quality = detect_quality(name)
                add_to_history("TORRENT: " + name, 0, 0, quality, "torrent",
                    name, size_mb, source="torrent", release_name=name)
            except Exception as he:
                logger.warning(f"Torrent history write failed: {he}")
        return jsonify(result)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/qb-status")
def api_qb_status():
    """Check qBittorrent connection."""
    try:
        from torrent import qb_status
        config = load_config()
        qb_cfg = config.get("qbittorrent", {})
        configured = bool(qb_cfg.get("host") and qb_cfg.get("host") != "http://localhost:8080")
        return jsonify({"connected": qb_status(), "configured": configured})
    except:
        return jsonify({"connected": False, "configured": False})


@app.route("/api/rbb-reset", methods=["POST"])
def api_rbb_reset():
    """Reset a 'found' RBB item back to searching so it retries the send."""
    try:
        from rbb_tracker import load_rbb_state, save_rbb_state
        data = request.json
        key = data.get("key", "")
        state = load_rbb_state()
        if key in state:
            state[key]["status"] = "searching"
            state[key].pop("link", None)
            state[key].pop("release_title", None)
            save_rbb_state(state)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/rbb-clear", methods=["POST"])
def api_rbb_clear():
    """Manually clear a completed RBB tracker entry."""
    try:
        from rbb_tracker import load_rbb_state, save_rbb_state
        data = request.json
        key = data.get("key", "")
        state = load_rbb_state()
        if key in state:
            del state[key]
            save_rbb_state(state)
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})

if __name__ == "__main__":
    try:
        from scheduler import start_scheduler
        start_scheduler()
    except Exception as e:
        logger.warning(f"Scheduler could not start: {e}")
    config = load_config()
    port = config.get("app", {}).get("port", 5000)
    logger.info(f"DDLBot starting on http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
