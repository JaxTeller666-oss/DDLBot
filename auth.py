"""
DDLBot Authentication Module
- IP whitelist: localhost, LAN, Tailscale never prompted
- Password protection for external access
- Session cookie valid for 30 days
- Read-only token for view-only sharing
"""

import os
import json
import hashlib
import secrets
import logging
from datetime import datetime, timedelta
from functools import wraps
from flask import request, redirect, url_for, make_response, session, jsonify

logger = logging.getLogger()

AUTH_CONFIG_PATH = "data/auth_config.json"
SESSIONS_PATH = "data/auth_sessions.json"

# IP ranges that never require authentication
WHITELISTED_PREFIXES = [
    "127.",       # localhost
    "10.",        # LAN
    "192.168.",   # LAN
    "100.",       # Tailscale
    "172.16.",    # Docker/internal
    "172.17.",
    "172.18.",
]

SESSION_DURATION_DAYS = 30


def load_auth_config():
    try:
        with open(AUTH_CONFIG_PATH) as f:
            return json.load(f)
    except:
        return {"enabled": False, "password_hash": None, "readonly_token": None}


def save_auth_config(cfg):
    with open(AUTH_CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)


def load_sessions():
    try:
        with open(SESSIONS_PATH) as f:
            return json.load(f)
    except:
        return {}


def save_sessions(sessions):
    with open(SESSIONS_PATH, "w") as f:
        json.dump(sessions, f, indent=2)


def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()


def is_whitelisted_ip(ip):
    """Check if IP is in trusted range (never prompted for password)."""
    if not ip:
        return True
    for prefix in WHITELISTED_PREFIXES:
        if ip.startswith(prefix):
            return True
    return False


def get_client_ip():
    """Get real client IP, handling proxies."""
    return (request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or request.remote_addr
            or "127.0.0.1")


def is_authenticated():
    """
    Check if current request is authenticated.
    Returns (is_auth, is_readonly)
    """
    cfg = load_auth_config()

    # Auth not enabled
    if not cfg.get("enabled"):
        return True, False

    # Whitelisted IP
    ip = get_client_ip()
    if is_whitelisted_ip(ip):
        return True, False

    # Check read-only token in query string or header
    readonly_token = cfg.get("readonly_token")
    if readonly_token:
        token_from_query = request.args.get("token", "")
        token_from_header = request.headers.get("X-DDLBot-Token", "")
        token_from_cookie = request.cookies.get("ddlbot_readonly_token", "")
        if (token_from_query == readonly_token or
                token_from_header == readonly_token or
                token_from_cookie == readonly_token):
            return True, True

    # Check session cookie
    session_token = request.cookies.get("ddlbot_session")
    if session_token:
        sessions = load_sessions()
        sess = sessions.get(session_token)
        if sess:
            expires = datetime.fromisoformat(sess["expires"])
            if datetime.now() < expires:
                return True, False
            else:
                # Expired session
                del sessions[session_token]
                save_sessions(sessions)

    return False, False


def create_session():
    """Create a new session token, return it."""
    token = secrets.token_urlsafe(32)
    sessions = load_sessions()
    sessions[token] = {
        "created": datetime.now().isoformat(),
        "expires": (datetime.now() + timedelta(days=SESSION_DURATION_DAYS)).isoformat()
    }
    # Clean expired sessions
    now = datetime.now()
    sessions = {k: v for k, v in sessions.items()
                if datetime.fromisoformat(v["expires"]) > now}
    sessions[token] = {
        "created": datetime.now().isoformat(),
        "expires": (datetime.now() + timedelta(days=SESSION_DURATION_DAYS)).isoformat()
    }
    save_sessions(sessions)
    return token


def set_password(password):
    """Set DDLBot password and enable auth."""
    cfg = load_auth_config()
    cfg["enabled"] = True
    cfg["password_hash"] = hash_password(password)
    if not cfg.get("readonly_token"):
        cfg["readonly_token"] = secrets.token_urlsafe(24)
    save_auth_config(cfg)
    return cfg["readonly_token"]


def check_password(password):
    """Verify password against stored hash."""
    cfg = load_auth_config()
    stored = cfg.get("password_hash")
    if not stored:
        return False
    return hash_password(password) == stored


def require_auth(readonly_allowed=True):
    """
    Decorator for Flask routes.
    readonly_allowed=True: read-only token can access this route
    readonly_allowed=False: full auth required (POST/write operations)
    """
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            auth, is_readonly = is_authenticated()
            if not auth:
                # API routes return JSON
                if request.path.startswith("/api/"):
                    return jsonify({"error": "unauthorized", "login_required": True}), 401
                # Web routes redirect to login
                return redirect("/login?next=" + request.path)
            # Block write operations for read-only users
            if is_readonly and not readonly_allowed:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "read-only access"}), 403
                return redirect("/")
            return f(*args, **kwargs)
        return decorated
    return decorator
