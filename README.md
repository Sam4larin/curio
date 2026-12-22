# Curio

**Discover something new every day.**

Curio gives you one interesting thing to learn about each day: something to read, a video to watch, or a small activity to try. It needs no account, no email and no sign-up.

**Live site:** https://curio-mrkq.onrender.com

## What you can do

- Open Home for your **daily discovery**, prepared for your timezone
- Press **Surprise me** for something random, or pick one of 12 categories
- **Read** articles and books, **watch** videos, or **try** hands-on activities
- Choose your interests and how surprising you want Curio to be
- **Save** discoveries, mark them done or skip them
- Search your saved items and your history
- Use it on your phone or your computer

## Privacy

There are no accounts. Each browser gets one anonymous cookie that keeps your saved items, history and settings; only a hash of it is stored. Curio never asks for your name or email. **Settings > Delete my data** erases everything stored for you, and visitors who have not returned in 180 days are removed automatically.

## Where discoveries come from

Wikipedia, Wikidata, YouTube, Open Library, and Curio's own activity collection. Every discovery links back to its original source. Wikipedia text is available under CC BY-SA.

## Built with

- **Backend:** Python, FastAPI, SQLAlchemy
- **Database:** SQLite, PostgreSQL
- **Frontend:** HTML, CSS and plain JavaScript
- Per-visitor rate limits protect the free quotas of the services Curio uses

## Run it on your computer

You need Python 3.12 or newer.

```
python -m venv .venv
.venv\Scripts\activate           # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # macOS/Linux: cp .env.example .env
```

Open `.env` and set at least `CURIO_CONTACT_URL` to a web address, such as your GitHub page (Wikipedia asks API users to identify themselves). Then start Curio:

```
uvicorn backend.app.main:app --reload
```

Open http://127.0.0.1:8000.

| Setting | Purpose |
| --- | --- |
| `CURIO_CONTACT_URL` | Required. A web address that identifies your copy of Curio |
| `YOUTUBE_API_KEY` | Optional. Enables video discoveries |
| `DATABASE_URL` | Optional. PostgreSQL connection string (empty means local SQLite) |
| `ANTHROPIC_API_KEY` | Optional. Turns on an AI "Ask Curio" assistant (off by default) |

All other settings are listed in `.env.example`.


## Tests

```
python -m pytest
```

## Project layout

```
backend/app/    API, discovery engine, visitors, rate limiting, scheduler
frontend/       index.html, css/style.css, js/app.js
tests/          automated tests
```
