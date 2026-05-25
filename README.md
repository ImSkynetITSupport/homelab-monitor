# homelab-monitor

A Python monitoring script for self-hosted homelab environments. Monitors service uptime, manages Cloudflare DDNS, and sends Telegram notifications when things go wrong.

## Features

- Monitors multiple services via HTTP health checks
- Detects service outages and recoveries in real time
- Automatic Cloudflare DDNS updates when your public IP changes
- Telegram notifications for all events
- Daily health summary at a configurable hour
- Fully configurable via environment variables — no hardcoded values

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/ImSkynetITSupport/homelab-monitor.git
cd homelab-monitor
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your actual values:

- `CLOUDFLARE_API_TOKEN` — Cloudflare API token with DNS edit permissions
- `CLOUDFLARE_ZONE_ID` — your Cloudflare zone ID
- `CLOUDFLARE_RECORD_NAME` — the DNS record to update (e.g. `plex.yourdomain.com`)
- `TELEGRAM_BOT_TOKEN` — token from @BotFather
- `TELEGRAM_CHAT_ID` — your chat ID from @userinfobot
- `SERVICE_URLS` — comma-separated list of URLs to monitor
- `CHECK_INTERVAL` — seconds between checks (default: 300)
- `DAILY_SUMMARY_HOUR` — hour to send daily summary (default: 8)

### 4. Run

```bash
python monitor.py
```

## Running on Windows at boot

Import the included Task Scheduler task or create one manually:
- Trigger: At startup
- Action: Run `python monitor.py` from the script directory
- Run with highest privileges

## Notifications

All notifications are sent via Telegram:

- 🔴 Service down alerts
- 🟢 Service recovery alerts  
- 🌐 IP change notifications
- 📊 Daily health summary