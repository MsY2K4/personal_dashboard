# Personal Dashboard

A self-hosted, single-user dashboard for your day: tasks, notes, reminders with notifications,
goals, habits, links and a Gemini chat. Built with Python (FastAPI), PostgreSQL or SQLite, and
plain HTML, CSS and JavaScript with no build step.

![Today page with sample data](docs/screenshot.png)

> Created for personal use and shared as-is, without warranty.

## Contents
- [Features](#features)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Cloud database](#cloud-database)
- [Notifications](#notifications)
- [Gemini chat](#gemini-chat)
- [Deployment](#deployment)
- [Security and privacy](#security-and-privacy)
- [Project structure](#project-structure)
- [Tests](#tests)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)

## Features
| Page | What it does |
|---|---|
| Today | Overdue and due tasks, next 7 days, undated tasks, reminders, habits, goals, pinned notes, quick capture, focus timer |
| Tasks | Collections, priority, due date, daily / weekly / monthly repeat |
| Notes | Collections, tags, pin, archive, light Markdown with code blocks |
| Reminders | One-time or repeating, snooze, in-app inbox, Web Push, optional daily summary |
| Chat | Streaming replies from Gemini, saved conversations, "Save as note" |
| Goals | Progress, target date, collections |
| Habits | Daily check-off and streaks |
| Links | Bookmarks in collections |
| Settings | Enable notifications, download a JSON backup, log out |

Also: global search, light and dark themes, phone-friendly layout and password login.

## Requirements
- Python 3.11 or newer
- Optional: a PostgreSQL database (for example [Neon](https://neon.com))
- Optional: a [Gemini API key](https://aistudio.google.com/apikey) for the chat

## Quick start

### Windows (PowerShell)
```powershell
git clone https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
cd YOUR-REPOSITORY
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/setup_env.py
.\.venv\Scripts\python.exe run.py
```

### Linux and macOS
```bash
git clone https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
cd YOUR-REPOSITORY
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/setup_env.py
.venv/bin/python run.py
```

`setup_env.py` creates `.env`, generates the random keys and asks you for a login password.
Use the Python inside `.venv` for every command (plain `python` does not have the packages
installed). Then open http://localhost:8000 and log in. It is safe to run again: it never overwrites a value
that is already filled in.

After the first setup on Windows you can double-click `start.bat`, which starts the server and
opens the browser.

### Optional: chat and cloud database
Open `.env` in a text editor. Each optional setting has a comment explaining where to get the
value: a Gemini key from [Google AI Studio](https://aistudio.google.com/apikey) for `GEMINI_API_KEY`,
and a connection string from [Neon](https://neon.com) for `DATABASE_URL`. Save and restart.

With `DATABASE_URL` empty, data is stored in a local `dashboard.db` file.

## Configuration
| Variable | Required | Default | Purpose |
|---|---|---|---|
| `APP_PASSWORD` | yes | | Login password, 8 characters minimum |
| `SECRET_KEY` | yes | | Signs the session cookie, 32 characters minimum |
| `DATABASE_URL` | no | local SQLite | PostgreSQL connection string |
| `APP_TIMEZONE` | no | `Africa/Casablanca` | Time zone for due dates and reminders |
| `DIGEST_HOUR` | no | off (`8` in the example file) | Hour of the daily task summary |
| `COOKIE_SECURE` | no | `false` | Set to `true` when served over HTTPS |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | for push | | Web Push keys |
| `VAPID_SUBJECT` | for push | placeholder | `mailto:` address given to push services |
| `CRON_SECRET` | for external cron | | Protects `/api/cron/dispatch` |
| `GEMINI_API_KEY` | for chat | | Gemini API key |
| `GEMINI_MODEL` | no | `gemini-3.8-flash` | Model name |
| `GEMINI_THINKING` | no | `low` | `low`, `medium`, `high` or `default` (supported levels depend on the model) |
| `SCHEDULER_ENABLED` | no | `true` | Run the reminder scheduler inside the app |
| `SCHEDULER_INTERVAL` | no | `30` | Seconds between scheduler checks |
| `HOST`, `PORT` | no | `127.0.0.1`, `8000` | Set in the system environment, not read reliably from `.env` |

Restart the app after changing `.env`.

## Cloud database
1. Create a project at [Neon](https://neon.com).
2. Click **Connect** and copy the connection string.
3. Set `DATABASE_URL=postgresql://user:password@host/dbname?sslmode=require`.
4. Restart. Missing tables are created automatically. `schema.sql` is a reference copy.

Supabase also works with its **Session pooler** connection string.

Switching databases does not copy existing data. Free plans have usage limits, so check your
provider's usage page.

## Notifications
Open **Settings > Enable on this device**, then **Send a test**. Repeat on each device.

- Push needs HTTPS, or `localhost`.
- On iPhone, add the site to the Home Screen first.
- The operating system must allow notifications from the browser.
- Reminders are sent only while the server is running.

## Gemini chat
1. Create a key at [Google AI Studio](https://aistudio.google.com/apikey).
2. Set `GEMINI_API_KEY` in `.env` and restart.
3. Open **Chat**.

The key stays on the server. Each request sends up to 30 previous messages of the current
conversation, and the 30 most recent conversations are listed. The free tier has rate limits, and
Google may use free-tier content to improve its products, so do not send confidential material.

## Deployment
The app runs on any host that supports Python or Docker. These steps are a guide and should be
verified with your provider.

**Example: Render**
1. Create a Web Service from your repository.
2. Build command: `pip install -r requirements.txt`. Start command: `python run.py`.
3. Add your variables in the host's **Environment** settings, plus `HOST=0.0.0.0`,
   `COOKIE_SECURE=true` and `PYTHON_VERSION=3.13.5`. Use a cloud `DATABASE_URL`.

**Docker**
```bash
docker build -t dashboard .
docker run --env-file .env -p 8000:8000 dashboard
```
Docker needs a PostgreSQL `DATABASE_URL`. In `.env`, do not put quotes around values.

**Hosts that sleep.** Free services may stop when idle, which also stops reminders. Use an
always-on host, or ask an external scheduler to call this every minute:
```
https://YOUR-APP/api/cron/dispatch
```
with the header `X-Cron-Secret: YOUR_CRON_SECRET`. `?key=YOUR_CRON_SECRET` also works, but the
secret may then appear in server logs.

Run **one** instance. The scheduler keeps its timing in memory. If a second copy (such as your
computer) uses the same database, its changes can take up to an hour to be noticed by the first.

## Security and privacy
**Never commit `.env`, `*.db` files or backup files.** `.gitignore` excludes them. Uploading
files through the GitHub website does not apply `.gitignore`, so use `git`.

Built-in protections:
- Signed, HttpOnly, SameSite session cookie, valid for 30 days
- Login is paused after 10 failed attempts within 5 minutes
- Custom request header required on changes (CSRF protection)
- Content Security Policy and escaping of user text
- Push subscriptions limited to known browser push services

Things to know:
- There is one user and one password. Use a long, unique one.
- The login pause is global, so someone else's failed attempts can delay your login.
- Changing `APP_PASSWORD` or `SECRET_KEY` logs out all devices.
- Data is not encrypted by the app itself.

**If a secret is exposed,** replace it: create a new Gemini key and delete the old one, reset the
database password, and generate new keys. New VAPID keys require enabling notifications again on
each device. Removing a file in a later commit does not remove it from Git history.

## Project structure
```
app/
  main.py          application, login, security headers
  config.py        settings from environment variables
  db.py, models.py database connection and tables
  schemas.py       input validation
  auth.py          password and session cookie
  scheduler.py     reminders and daily summary
  push.py          Web Push
  gemini.py        Gemini API client
  routers/         API endpoints
static/            frontend and service worker
scripts/           setup_env.py (first-time setup), generate_keys.py
tests/             automated tests
schema.sql         PostgreSQL schema (reference)
```

## Tests
```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q      # Windows: .\.venv\Scripts\python.exe -m pytest -q
```
Tests use a temporary SQLite database and a simulated
Gemini service. **Do not point `TEST_DATABASE_URL` at real data: the tests delete all tables.**

## Troubleshooting
| Problem | Solution |
|---|---|
| `Set APP_PASSWORD` or `Set SECRET_KEY` at startup | `.env` is missing or incomplete: run `scripts/setup_env.py` |
| `No module named ...` (for example `uvicorn`) | You used plain `python`. Use `.venv\Scripts\python.exe` (Windows) or `.venv/bin/python` |
| PowerShell blocks `Activate.ps1` | Not needed: call `.\.venv\Scripts\python.exe` directly |
| Chat says the model is not available | Change `GEMINI_MODEL` |
| Chat is slow | Use `GEMINI_THINKING=low` or a lighter model |
| No notifications | Check operating system and browser permissions, then **Send a test** |
| Old interface after an update | Reload with `Ctrl+F5` |

## License
MIT, see `LICENSE`. Replace `YOUR NAME` in that file with your name before publishing.

## Limitations
- Single user, English interface
- No file attachments or calendar view
- Backups can be downloaded but not imported
- New tables are created automatically, but changes to existing tables need a manual migration
