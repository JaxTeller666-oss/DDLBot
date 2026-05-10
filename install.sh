#!/bin/bash

# DDLBot install.sh
# Sets up DDLBot on macOS for the current user.

set -e

DDLBOT_DIR="$(cd "$(dirname "$0")" && pwd)"
USERNAME="$(whoami)"
PLIST_NAME="com.${USERNAME}.ddlbot"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_NAME}.plist"
LOG_DIR="$DDLBOT_DIR/logs"
DATA_DIR="$DDLBOT_DIR/data"

echo ""
echo "╔══════════════════════════════════════╗"
echo "║         DDLBot v8.0 Installer        ║"
echo "║     one Bot to download them all     ║"
echo "╚══════════════════════════════════════╝"
echo ""

# ── Check macOS ───────────────────────────────────────────────────────────────
if [[ "$OSTYPE" != "darwin"* ]]; then
    echo "❌  DDLBot currently requires macOS. Linux support is planned."
    exit 1
fi
echo "✅  macOS detected"

# ── Check Python 3.9+ ─────────────────────────────────────────────────────────
PYTHON=$(which python3 2>/dev/null || which python 2>/dev/null)
if [ -z "$PYTHON" ]; then
    echo "❌  Python 3 not found. Please install Python 3.9 or later."
    echo "    Download from: https://www.python.org/downloads/"
    exit 1
fi

PYTHON_VERSION=$($PYTHON -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
PYTHON_MAJOR=$($PYTHON -c "import sys; print(sys.version_info.major)")
PYTHON_MINOR=$($PYTHON -c "import sys; print(sys.version_info.minor)")

if [ "$PYTHON_MAJOR" -lt 3 ] || ([ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 9 ]); then
    echo "❌  Python $PYTHON_VERSION found, but DDLBot requires Python 3.9 or later."
    exit 1
fi
echo "✅  Python $PYTHON_VERSION found"

# ── Install dependencies ───────────────────────────────────────────────────────
echo ""
echo "📦  Installing Python dependencies..."
$PYTHON -m pip install -r "$DDLBOT_DIR/requirements.txt" --quiet
echo "✅  Dependencies installed"

# ── Create directories ─────────────────────────────────────────────────────────
echo ""
echo "📁  Creating directories..."
mkdir -p "$DATA_DIR"
mkdir -p "$LOG_DIR"
echo "✅  data/ and logs/ created"

# ── Copy config template ───────────────────────────────────────────────────────
if [ ! -f "$DATA_DIR/config.json" ]; then
    cp "$DATA_DIR/config.json.example" "$DATA_DIR/config.json"
    echo "✅  config.json created from template"
else
    echo "ℹ️   config.json already exists — skipping"
fi

if [ ! -f "$DATA_DIR/rbb_config.json" ]; then
    cp "$DATA_DIR/rbb_config.json.example" "$DATA_DIR/rbb_config.json"
    echo "✅  rbb_config.json created from template"
else
    echo "ℹ️   rbb_config.json already exists — skipping"
fi

# ── Create launchd plist ───────────────────────────────────────────────────────
echo ""
echo "🚀  Setting up auto-start service..."

cat > "$PLIST_PATH" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${PLIST_NAME}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${PYTHON}</string>
        <string>${DDLBOT_DIR}/app.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${DDLBOT_DIR}</string>
    <key>StandardOutPath</key>
    <string>${LOG_DIR}/ddlbot.log</string>
    <key>StandardErrorPath</key>
    <string>${LOG_DIR}/ddlbot.log</string>
    <key>RunAtLoad</key>
    <false/>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>10</integer>
</dict>
</plist>
EOF

echo "✅  Launchd plist created at $PLIST_PATH"

# ── Done ───────────────────────────────────────────────────────────────────────
echo ""
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║                    Installation complete!                    ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""
echo "  Next steps:"
echo ""
echo "  1. Edit your config:"
echo "     open $DATA_DIR/config.json"
echo ""
echo "     Required: myjdownloader credentials, TMDB API key,"
echo "               TMDB session ID, Real-Debrid API key"
echo ""
echo "  2. Start DDLBot:"
echo "     cd $DDLBOT_DIR && python3 app.py"
echo ""
echo "  3. Open your browser:"
echo "     http://localhost:8080"
echo ""
echo "  4. To start DDLBot automatically on login:"
echo "     launchctl load $PLIST_PATH"
echo ""
echo "  See README.md for full setup instructions."
echo ""
