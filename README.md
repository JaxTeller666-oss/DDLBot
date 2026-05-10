# DDLBot 🤖

> *one Bot to download them all*

DDLBot is a self-hosted automation tool that monitors your TV show watchlist and automatically finds and downloads episodes via direct download links (DDL). It runs as a background service on macOS, requires no manual intervention, and integrates with JDownloader for the actual downloading.

**Current version: v8.0**

---

## What it does

1. Reads your followed shows from your [TMDB](https://www.themoviedb.org/) watchlist
2. Monitors [rlsbb.ru](https://rlsbb.ru) via RSS feed + direct scraping for new releases
3. Picks the best available quality (4K → 1080p → 720p) from your preferred release groups
4. Sends the download link directly to JDownloader
5. Notifies you via Pushover when episodes are downloaded
6. Tracks everything in a local history

It also supports:
- **xREL integration** — detects releases early via xREL pre-notifications
- **Upgrade monitoring** — if only 720p is available, grabs it then upgrades to 1080p when it appears
- **Saved Versions tracker** — monitors for specific release groups (e.g. MeGusta HEVC) in parallel
- **Wrestling tab** — dedicated automation for WWE/AEW weekly shows and PPVs
- **Torrent fallback** — search TorrentLeech and public trackers via Jackett when DDL isn't available
- **Manual download flag** — for streaming-only shows (Netflix/Apple TV+), sends a reminder instead of searching
- **Trakt integration** — marks episodes as watched/collected automatically
- **Real-Debrid integration** — checks Rapidgator availability before sending

---

## Requirements

- **macOS** (tested on macOS Sonoma/Sequoia, Apple Silicon M2)
- **Python 3.9+**
- **[JDownloader 2](https://jdownloader.org/)** with a [MyJDownloader](https://my.jdownloader.org/) account
- **[TMDB](https://www.themoviedb.org/) account** — free, used for your watchlist and show data
- **[Pushover](https://pushover.net/)** account — optional but highly recommended for notifications

- **[Real-Debrid](https://real-debrid.com/)** (or similar — Premiumize, AllDebrid) — required to actually download from Rapidgator and other premium hosts. Without a premium link generator, JDownloader cannot access the download links DDLBot finds.

**Optional:**
- [Trakt](https://trakt.tv/) — for watched status tracking
- [Jackett](https://github.com/Jackett/Jackett) — for torrent search (TorrentLeech, public trackers)
- [qBittorrent](https://www.qbittorrent.org/) — required if using Jackett torrent fallback

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/JaxTeller666-oss/DDLBot.git
cd DDLBot
```

### 2. Install Python dependencies

```bash
pip3 install -r requirements.txt
```

### 3. Create the data directory

```bash
mkdir -p data logs
```

### 4. Configure DDLBot

Copy the example config and fill in your credentials:

```bash
cp data/config.json.example data/config.json
```

Edit `data/config.json` with your details — see [Configuration](#configuration) below.

### 5. Run DDLBot

```bash
python3 app.py
```

Open `http://localhost:8080` in your browser.

### 6. Set up auto-start (macOS)

To run DDLBot automatically on login, create a launchd plist:

```bash
cat > ~/Library/LaunchAgents/com.JaxTeller666-oss.ddlbot.plist << 'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.JaxTeller666-oss.ddlbot</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>/Users/JaxTeller666-oss/DDLBot/app.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/Users/JaxTeller666-oss/DDLBot</string>
    <key>StandardOutPath</key>
    <string>/Users/JaxTeller666-oss/DDLBot/logs/ddlbot.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/JaxTeller666-oss/DDLBot/logs/ddlbot.log</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>10</integer>
</dict>
</plist>
EOF

launchctl load ~/Library/LaunchAgents/com.JaxTeller666-oss.ddlbot.plist
```

---

## Configuration

All configuration is stored in `data/config.json`. Copy `data/config.json.example` as a starting point.

### Required fields

| Field | Description |
|-------|-------------|
| `myjdownloader.email` | Your MyJDownloader account email |
| `myjdownloader.password` | Your MyJDownloader account password |
| `myjdownloader.device_name` | Your JDownloader device name (as shown in MyJDownloader) |
| `tmdb_api_key` | Your TMDB API key — get one free at [themoviedb.org/settings/api](https://www.themoviedb.org/settings/api) |
| `tmdb_session_id` | Your TMDB session ID — see [TMDB Authentication](#tmdb-authentication) |
| `tmdb_account_id` | Your TMDB account ID |

### Optional fields

| Field | Description |
|-------|-------------|
| `pushover.user_key` | Pushover user key for notifications |
| `pushover.api_token` | Pushover app token |
| `real_debrid_api_key` | Real-Debrid API key — required for premium host access |
| `trakt_client_id` | Trakt app client ID |
| `trakt_client_secret` | Trakt app client secret |
| `jackett.host` | Jackett URL (default: `http://localhost:9117`) |
| `jackett.api_key` | Jackett API key |

### TMDB Authentication

1. Create a free account at [themoviedb.org](https://www.themoviedb.org/)
2. Go to Settings → API to get your API key
3. To get a session ID, use the TMDB API authentication flow or use the DDLBot Settings page once running

---

## First run

1. Open `http://localhost:8080`
2. Go to **Settings** and verify your JDownloader connection shows green
3. Go to **My Shows** and click **Sync Today** to import your TMDB watchlist
4. Shows airing today will appear in the dashboard queue
5. DDLBot will automatically search and download — or click **Check Now** to trigger immediately

---

## Tabs overview

| Tab | Description |
|-----|-------------|
| **Dashboard** | Main queue showing today's episodes and their download status |
| **One-Off** | Manual search for any release — DDL via rlsbb or torrent via Jackett |
| **My Shows** | Manage your tracked shows, quality settings, preferred release groups |
| **Wrestling** | Dedicated tab for WWE/AEW weekly shows and PPV events |
| **History** | Full download history with search and filter |
| **Stats** | Download statistics and release group reliability |
| **Hiatus** | Shows currently on hiatus with return date tracking |
| **Settings** | Configuration for JDownloader, quality, notifications, Trakt |

---

## Quality & Release Groups

DDLBot picks releases in this priority order by default:
```
2160p → 1080p HDR → 1080p → 720p → HDTV
```

You can configure **preferred release groups** per show (e.g. GRACE, ETHEL, FLUX). DDLBot will wait up to a configurable window for your preferred group before falling back to any available release.

---

## Saved Versions (RBB Tracker)

The Saved Versions tracker monitors for specific release groups running in parallel to the main queue. Useful for:
- P2P releases (e.g. RBB group)
- Specific encodes (e.g. MeGusta HEVC 1080p)

Configure via the Saved Versions accordion on the Dashboard, or edit `data/rbb_config.json` directly.

Files are automatically moved to your configured destination folder on your NAS/drive when the download completes.

---

## Jackett / Torrent Fallback

DDLBot includes an optional torrent search via [Jackett](https://github.com/Jackett/Jackett):

1. Install Jackett and configure your indexers (TorrentLeech recommended for private tracker quality)
2. Add your Jackett host and API key to `config.json`
3. Use the **Torrent Search** section in the One-Off tab

By default searches TorrentLeech only (fast). Check "Include public trackers" for broader results.

Requires [qBittorrent](https://www.qbittorrent.org/) for sending torrents.

---

## Known Limitations

- **macOS only** — launchd service management and some file paths are macOS-specific. Linux support is planned.
- **JSON storage** — all data is stored in flat JSON files. Concurrent write race conditions are possible under heavy load. SQLite migration planned for v9.0.
- **Files >10GB on rlsbb** — rlsbb uses protected.to wrapper links for large files which cannot be automatically resolved. Use Jackett/TorrentLeech for large files instead.
- **rlsbb availability** — DDLBot depends on rlsbb.ru being accessible. If rlsbb is down, the RSS and scraper fallback to Jackett automatically.

---

## Roadmap

- **v8.1** — Movie support via TorrentLeech + Watch This list improvements
- **v9.0** — SQLite migration for concurrent-safe data storage
- **Future** — Linux support, Usenet integration

---

## Tech Stack

- **Backend:** Python 3.9, Flask, APScheduler
- **Frontend:** Vanilla JS, HTML/CSS (no framework)
- **Data:** JSON flat files
- **Download:** JDownloader via MyJDownloader API
- **Show data:** TMDB API
- **Release detection:** rlsbb RSS + scraping, xREL API
- **Notifications:** Pushover, macOS native notifications

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Contributing & Issues

This is my first open source project — I'm not a professional developer, so there may be rough edges I've missed. That said, I actively maintain and develop DDLBot. If you run into issues, please open a GitHub issue and I'll do my best to help.

Pull requests are welcome. If you're planning something significant, open an issue first so we can discuss the approach.

## Disclaimer

DDLBot is a personal automation tool. You are responsible for ensuring your use complies with the laws and terms of service applicable in your jurisdiction.
