"""
寬宏售票 票況監控 - GitHub Actions 版本
每次由 Workflow 呼叫，執行一次檢查後結束。
Telegram Token / Chat ID 透過環境變數傳入（存在 GitHub Secrets）。
"""

import re
import os
import logging
import requests
from bs4 import BeautifulSoup
from datetime import datetime

# ====== 設定區 ======
PRODUCT_URL = "https://kham.com.tw/application/UTK02/UTK0201_00.aspx?PRODUCT_ID=P15VPHA7"

# 從 GitHub Secrets 讀取，不要直接填在這裡
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID   = os.environ["TELEGRAM_CHAT_ID"]

SESSION_KEYWORDS = []        # 留空 = 全部場次
EXCLUDE_KEYWORDS = ["輪椅席"]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


def send_telegram(message: str) -> None:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            data={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": message,
                "parse_mode": "HTML",
                "disable_web_page_preview": "false",
            },
            timeout=10,
        )
        if r.status_code != 200:
            logging.warning(f"Telegram 回應異常: {r.status_code} {r.text}")
    except Exception as e:
        logging.error(f"Telegram 發送失敗: {e}")


def fetch_page() -> str | None:
    try:
        r = requests.get(PRODUCT_URL, headers=HEADERS, timeout=15)
        r.encoding = "utf-8"
        if r.status_code == 200:
            return r.text
        logging.warning(f"頁面回應 {r.status_code}")
    except Exception as e:
        logging.error(f"抓頁面失敗: {e}")
    return None


def parse_sessions(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    sessions = []
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue
        date_text     = tds[0].get_text(strip=True)
        location_text = tds[1].get_text(" ", strip=True)
        price_cell    = tds[2]
        if not re.search(r"\d{4}/\d{1,2}/\d{1,2}", date_text):
            continue
        has_strike = bool(price_cell.find(["s", "strike", "del"]))
        price_text = price_cell.get_text(strip=True)
        sessions.append({
            "date":      date_text,
            "location":  location_text,
            "price":     price_text,
            "available": not has_strike,
        })
    return sessions


def should_notify(session: dict) -> bool:
    full_text = session["date"] + " " + session["location"]
    for kw in EXCLUDE_KEYWORDS:
        if kw in full_text:
            return False
    if SESSION_KEYWORDS:
        return any(kw in full_text for kw in SESSION_KEYWORDS)
    return True


def main():
    html = fetch_page()
    if html is None:
        logging.error("無法抓取頁面，本輪跳過")
        return

    sessions = parse_sessions(html)
    if not sessions:
        logging.warning("解析不到任何場次，可能頁面結構改變")
        return

    logging.info(f"本輪檢查 {len(sessions)} 個場次")

    found_any = False
    for s in sessions:
        icon = "🟢 有票" if s["available"] else "🔴 售罄"
        logging.info(f"  {icon}  {s['date']}  {s['location'][:40]}")

        if s["available"] and should_notify(s):
            found_any = True
            msg = (
                f"🎫 <b>有票了！</b>\n\n"
                f"📅 {s['date']}\n"
                f"📍 {s['location']}\n"
                f"💰 {s['price']}\n\n"
                f"👉 <a href=\"{PRODUCT_URL}\">立刻前往購票</a>\n"
                f"⏰ {datetime.now().strftime('%H:%M:%S')}"
            )
            send_telegram(msg)
            logging.info(f"  ✉️  已發送通知：{s['date']}")

    if not found_any:
        logging.info("全數售罄，無需通知")


if __name__ == "__main__":
    main()
