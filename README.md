# IMAX Booking Monitor: Avengers: Doomsday (Scene Cinemas District 5)

Checks every 15 minutes on GitHub Actions. When IMAX showtimes appear on **any** date, it sends a Telegram message and an email listing each IMAX date and time, then disables itself so you're alerted once.

## What it checks

Scene Cinemas loads each date's showtimes from
`<movie page>?business_day=DD-MM-YYYY&ajax=1`, grouped into format blocks
(today only "Standard & Deluxe" exists). Each run:

1. Reads the movie page and collects every listed date (currently 16–23 Dec).
2. Fetches each date's showtimes and looks for a format block whose label contains **IMAX** (e.g. "IMAX with Laser").
3. Also scans *Now Showing* and *Coming Soon* for a **separate** IMAX listing (e.g. `avengers-doomsday-imax.html`), because the current page's address is the Infinity Vision / ScreenX / 4DX version and the cinema may publish IMAX as its own page.
4. Alerts with the dates and times found (sold-out times are marked).

No browser is needed, so each run takes a few seconds.

## Setup (about 10 minutes)

### 1. Create the repo
Create a **public** GitHub repo (unlimited free Actions minutes; nothing secret is in the files) and upload everything, keeping the `.github/workflows/` path.

### 2. Telegram bot
1. In Telegram, message **@BotFather**, send `/newbot`, and copy the token.
2. Send any message to your new bot.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `chat.id`.

### 3. Email (Gmail)
Turn on 2-Step Verification, then create an **App Password** (Google Account → Security → App passwords). Use it as `SMTP_PASS`.

### 4. Add repo secrets
Settings → Secrets and variables → Actions → New repository secret:

| Secret | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | from BotFather |
| `TELEGRAM_CHAT_ID` | from getUpdates |
| `SMTP_USER` | your Gmail address |
| `SMTP_PASS` | the app password |
| `EMAIL_TO` | where to send (optional, defaults to SMTP_USER) |

### 5. Test the alerts
Actions → Cinema booking monitor → Run workflow → tick **test_alert** → Run. You should get a Telegram message and an email.

### 6. First real run
Run it again without test_alert. The log should show
`Formats on main listing: ['Standard & Deluxe']` and `No IMAX showtimes yet.`

## Notes
- Schedules run in UTC and can be delayed a few minutes when GitHub is busy.
- After an alert the workflow is disabled. To watch something else, edit `config.json` and re-enable it in the Actions tab.
- GitHub pauses scheduled workflows in public repos after 60 days without commits.
- If the site is down or times out, the run logs a warning and tries again next time, with no false alert.
- The site's booking may show a "maintenance" popup; that doesn't affect the check, but you may need to book at the counter if it persists.
