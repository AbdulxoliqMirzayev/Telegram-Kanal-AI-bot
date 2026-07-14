# Telegram Financial News Auto-Post Bot

Async Telegram bot for short Uzbek/Russian financial posts. By default it posts 5 times per day: 2 random financial literacy lessons, 1 web-sourced financial news item, and 2 latest Telegram-channel news items.

## Features

- 5 default daily posts in `Asia/Tashkent`, configurable with `DAILY_POST_COUNT`
- Bilingual `UZ`/`RU` post format with short conclusions in both languages
- Separate web sources for financial literacy and regular financial/economic news
- Public Telegram channel scraping without login code by default
- Optional Telethon session mode with `USE_TELETHON=true`
- Photo/video posting when a source post contains media
- Image is required by default for every post; OpenAI generates a natural photorealistic image when source media is missing
- Financial literacy posts end with a short conclusion; news posts end with a short market-impact note
- Telegram posts do not show source links in the public channel post
- Topic filtering before translation to reduce API usage
- SQLite deduplication with 30-day cleanup
- Faithful OpenAI translation via `gpt-5.5` when `OPENAI_API_KEY` is set
- Google Translate fallback via `deep-translator`
- Button menu with `/start` or `/menu`
- `/status` command for today's count and next scheduled post
- `/schedule` command for the full visual posting schedule
- `/session` command for Telegram source mode diagnostics
- `/test literacy`, `/test news`, or `/test telegram` admin-only command
- Railway Docker deploy with persistent `/app/data` volume

## Environment

Copy `.env.example` to `.env` for local development and fill in real values.

```bash
cp .env.example .env
```

Required variables:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHANNEL_ID` or `TELEGRAM_CHANNEL_IDS`
- `ADMIN_USER_IDS`
- `OPENAI_API_KEY` for the default required fallback image generation

Source variables:

- `DAILY_POST_COUNT`: default `5`; used to auto-build a daily random schedule with 2 financial literacy slots.
- `POST_SCHEDULE`: optional exact override. Types: `literacy`, `web_news`, `telegram`.
- `TELEGRAM_SOURCE_CHANNELS`: Telegram usernames or links, comma-separated.
- `NEWS_WEB_SOURCE_URLS`: regular financial/economic news pages or RSS feeds.
- `FINANCIAL_LITERACY_WEB_SOURCE_URLS`: financial literacy pages.
- `GENERATE_IMAGE_IF_MISSING`: default `true`; generates a topic image with OpenAI when source media is missing.
- `REQUIRE_IMAGE_FOR_POSTS`: default `true`; skips text-only posting if no usable image is available.
- `OPENAI_IMAGE_MODEL`: default `gpt-image-2`.

Recommended variables:

- `DATA_DIR=data` locally, `/app/data` on Railway
- `TELETHON_SESSION_PATH=data/session.session` locally, `/app/data/session.session` on Railway
- `USE_TELETHON=false` for login-code-free public channel scraping

## Local Run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Run `python setup_session.py` only if you set `USE_TELETHON=true`.

## Railway Deploy

1. Push this project to GitHub.
2. Create a Railway project from the GitHub repository.
3. Add environment variables from `.env.example` in Railway.
4. Mount a Railway Volume at `/app/data`.
5. Set `DATA_DIR=/app/data`, `DB_PATH=/app/data/posted_news.sqlite3`, and `TELETHON_SESSION_PATH=/app/data/session.session`.
6. Deploy. Docker runs `python main.py`.

If `USE_TELETHON=true`, run `python setup_session.py` once in an interactive environment, save `/app/data/session.session`, then redeploy.

Railway uses `Dockerfile` and `railway.toml`.

Railway volume note: Railway mounts volumes at runtime. If you mount the volume to `/app/data`, SQLite state persists between deploys.
