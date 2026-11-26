#!/usr/bin/env python3
"""Scene Cinemas IMAX booking monitor.

How the site works (checked Nov 2026):
- The movie page lists dates as <li class="calanderdays" id="data-DD-MM-YYYY">.
- Each date's showtimes load from  <movie_url>?business_day=DD-MM-YYYY&ajax=1
- Each format is a block: <div class="ex_stand_content"><span class="ex_stand">LABEL</span> ...
  Bookable times link to /showtime-<id>; sold-out ones have class "showtime_soldout".

The monitor alerts (Telegram + email) when any date has a block whose label
contains the format keyword (default "IMAX"), or when a separate IMAX listing
of the movie appears on the Now Showing / Coming Soon pages.
"""
import json
import os
import re
import smtplib
import ssl
import sys
import time
import urllib.parse
import urllib.request
from email.message import EmailMessage

from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
LISTING_PAGES = ["/home", "/next_releasing"]


# ---------------------------------------------------------------- fetching
def get(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "en,ar;q=0.8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def site_root(url):
    p = urllib.parse.urlparse(url)
    return f"{p.scheme}://{p.netloc}"


# ---------------------------------------------------------------- parsing
def parse_days(html):
    return list(dict.fromkeys(re.findall(r'id="data-(\d{2}-\d{2}-\d{4})"', html)))


def parse_blocks(html):
    """Return [(format_label, [(time, bookable_bool), ...]), ...]."""
    soup = BeautifulSoup(html, "html.parser")
    blocks = []
    for block in soup.select(".ex_stand_content"):
        label_el = block.select_one(".ex_stand")
        label = label_el.get_text(" ", strip=True) if label_el else ""
        times = []
        for a in block.select("a"):
            t = a.get_text(" ", strip=True)
            if not t:
                continue
            bookable = "showtime-" in (a.get("href") or "") and \
                "showtime_soldout" not in (a.get("class") or [])
            times.append((t, bookable))
        blocks.append((label, times))
    return blocks


def scan_movie(url, keyword, match_all_blocks=False, pause=1.0):
    """Return ({day: [(label, times)]} for matching formats, all labels seen)."""
    main_html = get(url)
    days = parse_days(main_html)
    found, seen = {}, set()

    pages = [(d, f"{url}?business_day={d}&ajax=1") for d in days] or [("today", None)]
    for day, day_url in pages:
        html = main_html if day_url is None else get(day_url)
        for label, times in parse_blocks(html):
            seen.add(label)
            if times and (match_all_blocks or keyword.lower() in label.lower()):
                found.setdefault(day, []).append((label, times))
        if day_url:
            time.sleep(pause)  # be polite to the site
    return found, seen


def find_other_listings(movie_url, title_slug, keyword):
    """Look for a separate listing such as avengers-doomsday-imax.html."""
    root = site_root(movie_url)
    current = urllib.parse.urlparse(movie_url).path.rsplit("/", 1)[-1]
    urls = set()
    for path in LISTING_PAGES:
        try:
            html = get(root + path)
        except Exception as e:
            print(f"::warning::Could not read {path}: {e}")
            continue
        for slug in re.findall(r'movie-details/([^"\'?#]+\.html)', html):
            if slug.startswith(title_slug) and slug != current \
                    and keyword.lower() in slug.lower():
                urls.add(f"{root}/movie-details/{slug}")
    return sorted(urls)


# ---------------------------------------------------------------- alerting
def send_telegram(msg):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("Telegram not configured, skipping.")
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
    urllib.request.urlopen(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=20)
    print("Telegram sent.")
    return True


def send_email(subject, body):
    host = os.getenv("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.getenv("SMTP_PORT") or 465)
    user, pw = os.getenv("SMTP_USER"), os.getenv("SMTP_PASS")
    to = os.getenv("EMAIL_TO") or user
    if not (user and pw and to):
        print("Email not configured, skipping.")
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.set_content(body)
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
            s.login(user, pw)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as s:
            s.starttls(context=ctx)
            s.login(user, pw)
            s.send_message(msg)
    print("Email sent.")
    return True


def notify(subject, body):
    sent = False
    for name, fn in (("Telegram", lambda: send_telegram(f"{subject}\n\n{body}")),
                     ("Email", lambda: send_email(subject, body))):
        try:
            sent = fn() or sent
        except Exception as e:
            print(f"::warning::{name} failed: {e}")
    return sent


def set_output(key, value):
    path = os.getenv("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")


def format_report(results):
    lines = []
    for url, found in results.items():
        lines.append(url)
        for day, blocks in found.items():
            for label, times in blocks:
                t = ", ".join(tm if ok else f"{tm} (sold out)" for tm, ok in times)
                lines.append(f"  {day} · {label}: {t}")
    return "\n".join(lines)


# ---------------------------------------------------------------- main
def main():
    with open("config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    movie, url = cfg["movie"], cfg["movie_url"]
    keyword = cfg.get("format_keyword", "IMAX")
    title_slug = cfg.get("title_slug", "")

    if (os.getenv("TEST_ALERT") or "").lower() == "true":
        ok = notify(f"🧪 Test: {keyword} monitor for {movie}",
                    f"Alerts are working. Watching:\n{url}")
        sys.exit(0 if ok else 1)

    results = {}
    try:
        found, seen = scan_movie(url, keyword)
        print(f"Formats on main listing: {sorted(seen) or 'none'}")
        if found:
            results[url] = found
        if title_slug:
            for other in find_other_listings(url, title_slug, keyword):
                print(f"Found separate listing: {other}")
                o_found, _ = scan_movie(other, keyword, match_all_blocks=True)
                if o_found:
                    results[other] = o_found
    except Exception as e:
        print(f"::warning::Check failed, will retry next run: {e}")
        return

    if not results:
        print(f"No {keyword} showtimes yet.")
        return

    report = format_report(results)
    print(report)
    if notify(f"🎬 {keyword} booking is OPEN: {movie}", f"{report}\n\nBook now!"):
        set_output("opened", "true")
    else:
        print("::error::Booking is open but no alert could be sent.")
        sys.exit(1)


if __name__ == "__main__":
    main()
