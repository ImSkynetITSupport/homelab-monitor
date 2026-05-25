#!/usr/bin/env python3
"""
homelab-monitor
===============
Monitors homelab services and Cloudflare DDNS.
Sends Telegram notifications when services go down or IPs change.
Sends a daily health summary at a configured hour.
"""

import os
import time
import logging
import requests
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("monitor.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

# ── Config ────────────────────────────────────────────────────────────────────
CF_TOKEN       = os.getenv("CLOUDFLARE_API_TOKEN", "")
CF_ZONE_ID     = os.getenv("CLOUDFLARE_ZONE_ID", "")
CF_RECORD_NAME = os.getenv("CLOUDFLARE_RECORD_NAME", "")
TG_TOKEN       = os.getenv("TELEGRAM_BOT_TOKEN", "")
TG_CHAT_ID     = os.getenv("TELEGRAM_CHAT_ID", "")
SERVICE_URLS   = [s.strip() for s in os.getenv("SERVICE_URLS", "").split(",") if s.strip()]
CHECK_INTERVAL      = int(os.getenv("CHECK_INTERVAL", 300))
DAILY_SUMMARY_HOUR  = int(os.getenv("DAILY_SUMMARY_HOUR", 8))
REQUEST_TIMEOUT     = int(os.getenv("REQUEST_TIMEOUT", 10))

CF_HEADERS = {
    "Authorization": f"Bearer {CF_TOKEN}",
    "Content-Type": "application/json",
}

# ── State ─────────────────────────────────────────────────────────────────────
service_status = {url: True for url in SERVICE_URLS}
last_summary_date = None


# ── Telegram ──────────────────────────────────────────────────────────────────
def send_telegram(message: str):
    if not TG_TOKEN or not TG_CHAT_ID:
        log.warning("Telegram not configured.")
        return
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            json={"chat_id": TG_CHAT_ID, "text": message, "parse_mode": "Markdown"},
            timeout=10,
        )
        if not r.json().get("ok"):
            log.error(f"Telegram error: {r.json()}")
    except Exception as e:
        log.error(f"Telegram send failed: {e}")


# ── Service Checks ────────────────────────────────────────────────────────────
def check_service(url: str) -> bool:
    try:
        r = requests.get(url, timeout=REQUEST_TIMEOUT, allow_redirects=True)
        return r.status_code < 500
    except Exception:
        return False


def check_all_services() -> dict:
    results = {}
    for url in SERVICE_URLS:
        results[url] = check_service(url)
    return results


def process_service_results(results: dict):
    global service_status
    for url, is_up in results.items():
        was_up = service_status.get(url, True)
        if was_up and not is_up:
            log.warning(f"SERVICE DOWN: {url}")
            send_telegram(f"🔴 *Service Down*\n`{url}` is not responding.")
        elif not was_up and is_up:
            log.info(f"SERVICE RECOVERED: {url}")
            send_telegram(f"🟢 *Service Recovered*\n`{url}` is back online.")
        service_status[url] = is_up


# ── Cloudflare DDNS ───────────────────────────────────────────────────────────
def get_public_ip() -> str:
    providers = [
        "https://api.ipify.org",
        "https://icanhazip.com",
        "https://api4.my-ip.io/ip",
    ]
    for url in providers:
        try:
            r = requests.get(url, timeout=10)
            ip = r.text.strip()
            if ip:
                return ip
        except Exception:
            continue
    log.error("Could not determine public IP.")
    return ""


def get_cf_record() -> tuple[str, str]:
    try:
        r = requests.get(
            f"https://api.cloudflare.com/client/v4/zones/{CF_ZONE_ID}/dns_records",
            headers=CF_HEADERS,
            params={"type": "A", "name": CF_RECORD_NAME},
            timeout=10,
        )
        data = r.json()
        if data.get("success") and data["result"]:
            record = data["result"][0]
            return record["id"], record["content"]
        return "", ""
    except Exception as e:
        log.error(f"Cloudflare API error: {e}")
        return "", ""


def update_cf_record(record_id: str, new_ip: str):
    try:
        r = requests.put(
            f"https://api.cloudflare.com/client/v4/zones/{CF_ZONE_ID}/dns_records/{record_id}",
            headers=CF_HEADERS,
            json={"type": "A", "name": CF_RECORD_NAME, "content": new_ip, "ttl": 300, "proxied": False},
            timeout=10,
        )
        if r.json().get("success"):
            log.info(f"Cloudflare DNS updated → {new_ip}")
        else:
            log.error(f"Cloudflare update failed: {r.json().get('errors')}")
    except Exception as e:
        log.error(f"Cloudflare update error: {e}")


def check_and_update_ddns():
    public_ip = get_public_ip()
    if not public_ip:
        return

    record_id, cf_ip = get_cf_record()
    if not record_id:
        return

    if public_ip == cf_ip:
        log.info(f"IP unchanged ({public_ip}) — no update needed.")
    else:
        log.info(f"IP changed: {cf_ip} → {public_ip} — updating Cloudflare...")
        update_cf_record(record_id, public_ip)
        send_telegram(f"🌐 *IP Address Changed*\n`{cf_ip}` → `{public_ip}`\nCloudflare DNS updated.")


# ── Daily Summary ─────────────────────────────────────────────────────────────
def send_daily_summary():
    public_ip = get_public_ip()
    results = check_all_services()
    up   = [url for url, status in results.items() if status]
    down = [url for url, status in results.items() if not status]

    lines = ["📊 *Daily Homelab Summary*", f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}",
             f"🌐 Public IP: `{public_ip}`", ""]

    if up:
        lines.append("✅ *Services Up:*")
        for url in up:
            lines.append(f"  • `{url}`")

    if down:
        lines.append("❌ *Services Down:*")
        for url in down:
            lines.append(f"  • `{url}`")

    if not down:
        lines.append("\n🟢 All systems operational.")

    send_telegram("\n".join(lines))
    log.info("Daily summary sent.")


def check_daily_summary():
    global last_summary_date
    now = datetime.now()
    if now.hour == DAILY_SUMMARY_HOUR and now.date() != last_summary_date:
        last_summary_date = now.date()
        send_daily_summary()


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    log.info("=" * 60)
    log.info("Homelab Monitor starting...")
    log.info(f"Monitoring {len(SERVICE_URLS)} services every {CHECK_INTERVAL}s")
    log.info("=" * 60)

    send_telegram("🚀 *Homelab Monitor Started*\nMonitoring services and DDNS.")

    # Initial checks
    check_and_update_ddns()
    results = check_all_services()
    process_service_results(results)

    while True:
        time.sleep(CHECK_INTERVAL)
        try:
            check_and_update_ddns()
            results = check_all_services()
            process_service_results(results)
            check_daily_summary()
        except Exception as e:
            log.error(f"Monitor loop error: {e}")


if __name__ == "__main__":
    main()