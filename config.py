from __future__ import annotations

import os
import random
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


def _as_int(value: str | None, default: int = 0) -> int:
    if value is None or not value.strip():
        return default
    return int(value)


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def _admin_ids(value: str | None) -> set[int]:
    ids: set[int] = set()
    for raw_id in _split_csv(value):
        try:
            ids.add(int(raw_id))
        except ValueError:
            continue
    return ids


def _channel_ids(primary_channel: str, multi_channels: str | None) -> list[str]:
    channels = [
        channel
        for channel in _split_csv(multi_channels)
        if not _is_placeholder_channel(channel)
    ]
    if channels:
        return channels
    if primary_channel and not _is_placeholder_channel(primary_channel):
        return [primary_channel]
    return []


def _is_placeholder_channel(channel: str) -> bool:
    normalized = channel.strip().lower()
    return normalized in {
        "@your_channel_id",
        "@your_second_channel",
        "@your_third_channel",
        "your_channel_id",
        "your_second_channel",
        "your_third_channel",
    }


def _source_name_from_url(url: str) -> str:
    lowered = url.lower()
    if "apnews" in lowered:
        return "AP News"
    if "reuters" in lowered:
        return "Reuters"
    if "cnbc" in lowered:
        return "CNBC"
    if "marketwatch" in lowered:
        return "MarketWatch"
    if "investor.gov" in lowered:
        return "Investor.gov"
    if "bettermoneyhabits" in lowered:
        return "Better Money Habits"
    if "fdic.gov" in lowered:
        return "FDIC Money Smart"
    if "nerdwallet" in lowered:
        return "NerdWallet"
    if "ramseysolutions" in lowered:
        return "Ramsey Solutions"
    if "tradingview" in lowered:
        return "TradingView"
    if "webull" in lowered:
        return "Webull"
    if "yahoo" in lowered:
        return "Yahoo Finance"
    if "investing" in lowered:
        return "Investing.com"
    host = lowered.split("//", maxsplit=1)[-1].split("/", maxsplit=1)[0]
    return host.replace("www.", "").split(".", maxsplit=1)[0].title()


def _web_sources_from_env(value: str | None) -> list[dict[str, str]]:
    urls = _split_csv(value)
    return [{"url": url, "type": _source_name_from_url(url)} for url in urls]


def _normalize_post_type(source_type: str) -> str:
    normalized = source_type.strip().lower().replace("-", "_")
    aliases = {
        "web": "literacy",
        "lesson": "literacy",
        "lessons": "literacy",
        "literacy": "literacy",
        "financial_literacy": "literacy",
        "savodxonlik": "literacy",
        "web_news": "web_news",
        "news_web": "web_news",
        "news": "web_news",
        "telegram": "telegram",
        "tg": "telegram",
        "smart": "smart",
        "auto": "smart",
        "aqlli": "smart",
    }
    return aliases.get(normalized, "")


def _post_schedule_from_env(value: str | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for item in _split_csv(value):
        try:
            time_text, source_type = item.rsplit(":", maxsplit=1)
        except ValueError:
            continue
        source_type = _normalize_post_type(source_type)
        if source_type not in {"literacy", "web_news", "telegram", "smart"}:
            continue
        try:
            hour, minute = time_text.split(":", maxsplit=1)
        except ValueError:
            continue
        if not (hour.isdigit() and minute.isdigit()):
            continue
        hour_int = int(hour)
        minute_int = int(minute)
        if not (0 <= hour_int <= 23 and 0 <= minute_int <= 59):
            continue
        pairs.append((f"{hour_int:02d}:{minute_int:02d}", source_type))
    return pairs


def build_default_post_schedule(count: int) -> list[tuple[str, str]]:
    if count < 1 or count > 24:
        count = 5

    start_minutes = 8 * 60
    end_minutes = 20 * 60 + 30
    if count == 1:
        minutes = [start_minutes]
    else:
        step = (end_minutes - start_minutes) / (count - 1)
        minutes = [round(start_minutes + step * index) for index in range(count)]

    post_types = _default_post_types(count)
    schedule: list[tuple[str, str]] = []
    for minute_value, post_type in zip(minutes, post_types, strict=False):
        hour = minute_value // 60
        minute = minute_value % 60
        schedule.append((f"{hour:02d}:{minute:02d}", post_type))
    return schedule


def _default_post_types(count: int) -> list[str]:
    if count == 1:
        return ["smart"]
    literacy_count = min(2, max(count, 0))
    remaining_count = max(count - literacy_count, 0)
    post_types = ["literacy"] * literacy_count
    if remaining_count:
        post_types.append("web_news")
        remaining_count -= 1
    post_types.extend(["telegram"] * remaining_count)
    random.shuffle(post_types)
    return post_types


DATA_DIR = Path(os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or "data")
DB_PATH = Path(os.getenv("DB_PATH", str(DATA_DIR / "posted_news.sqlite3")))
TELETHON_SESSION_PATH = Path(
    os.getenv("TELETHON_SESSION_PATH", str(DATA_DIR / "session.session"))
)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID", "").strip()
CHANNEL_IDS = _channel_ids(CHANNEL_ID, os.getenv("TELEGRAM_CHANNEL_IDS"))
TELEGRAM_API_ID = _as_int(os.getenv("TELEGRAM_API_ID"))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
TELEGRAM_PHONE = os.getenv("TELEGRAM_PHONE", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5").strip() or "gpt-5.5"
OPENAI_IMAGE_MODEL = os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2").strip() or "gpt-image-2"
OPENAI_IMAGE_SIZE = os.getenv("OPENAI_IMAGE_SIZE", "1024x1024").strip() or "1024x1024"
OPENAI_IMAGE_QUALITY = os.getenv("OPENAI_IMAGE_QUALITY", "high").strip() or "high"
GENERATE_IMAGE_IF_MISSING = _as_bool(os.getenv("GENERATE_IMAGE_IF_MISSING"), True)
REQUIRE_IMAGE_FOR_POSTS = _as_bool(os.getenv("REQUIRE_IMAGE_FOR_POSTS"), True)
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent").strip() or "Asia/Tashkent"
ADMIN_USER_IDS = _admin_ids(os.getenv("ADMIN_USER_IDS"))
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "20"))
DAILY_POST_COUNT = _as_int(os.getenv("DAILY_POST_COUNT"), 5)
USE_TELETHON = os.getenv("USE_TELETHON", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
HTTP_USER_AGENT = os.getenv(
    "HTTP_USER_AGENT",
    (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
)
GENERATED_MEDIA_DIR = Path(os.getenv("GENERATED_MEDIA_DIR", str(DATA_DIR / "generated_media")))

DEFAULT_TELEGRAM_SOURCES = [
    "ReutersBusiness",
    "Bloomberg",
    "coindesk",
    "investing_com",
    "cointelegraph",
    "FT_Markets",
]

DEFAULT_NEWS_WEB_SOURCES = [
    {"url": "https://www.tradingview.com/news/", "type": "TradingView"},
    {"url": "https://finance.yahoo.com/news/rssindex", "type": "Yahoo Finance"},
    {"url": "https://www.investing.com/rss/news_25.rss", "type": "Investing.com"},
    {"url": "https://www.investing.com/rss/news_95.rss", "type": "Investing.com"},
]

DEFAULT_FINANCIAL_LITERACY_WEB_SOURCES = [
    {
        "url": "https://bettermoneyhabits.bankofamerica.com/en/saving-budgeting/creating-a-budget",
        "type": "Better Money Habits",
    },
    {
        "url": "https://bettermoneyhabits.bankofamerica.com/en/saving-budgeting/emergency-fund-tips",
        "type": "Better Money Habits",
    },
    {"url": "https://www.nerdwallet.com/finance/learn/how-to-budget", "type": "NerdWallet"},
    {"url": "https://www.investor.gov/introduction-investing", "type": "Investor.gov"},
    {
        "url": "https://bettermoneyhabits.bankofamerica.com/en/credit",
        "type": "Better Money Habits",
    },
    {
        "url": "https://bettermoneyhabits.bankofamerica.com/en/debt",
        "type": "Better Money Habits",
    },
    {"url": "https://www.fdic.gov/consumer-resource-center/money-smart", "type": "FDIC Money Smart"},
]

DEFAULT_POST_SCHEDULE = build_default_post_schedule(DAILY_POST_COUNT)
ENV_POST_SCHEDULE = _post_schedule_from_env(os.getenv("POST_SCHEDULE"))
RANDOMIZE_DAILY_POST_SCHEDULE = not ENV_POST_SCHEDULE
TELEGRAM_SOURCES = _split_csv(os.getenv("TELEGRAM_SOURCE_CHANNELS")) or DEFAULT_TELEGRAM_SOURCES
NEWS_WEB_SOURCES = (
    _web_sources_from_env(os.getenv("NEWS_WEB_SOURCE_URLS"))
    or DEFAULT_NEWS_WEB_SOURCES
)
FINANCIAL_LITERACY_WEB_SOURCES = (
    _web_sources_from_env(os.getenv("FINANCIAL_LITERACY_WEB_SOURCE_URLS"))
    or _web_sources_from_env(os.getenv("WEB_SOURCE_URLS"))
    or DEFAULT_FINANCIAL_LITERACY_WEB_SOURCES
)
WEB_SOURCES = FINANCIAL_LITERACY_WEB_SOURCES
POST_SCHEDULE = ENV_POST_SCHEDULE or DEFAULT_POST_SCHEDULE
SCHEDULE = [time_text for time_text, _source_type in POST_SCHEDULE]


def timezone() -> ZoneInfo:
    return ZoneInfo(TIMEZONE)


def ensure_runtime_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    TELETHON_SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
    GENERATED_MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def validate_required_env() -> None:
    missing: list[str] = []
    if not BOT_TOKEN:
        missing.append("TELEGRAM_BOT_TOKEN")
    if not CHANNEL_IDS:
        missing.append("TELEGRAM_CHANNEL_ID or TELEGRAM_CHANNEL_IDS")
    if REQUIRE_IMAGE_FOR_POSTS and GENERATE_IMAGE_IF_MISSING and not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY for required fallback image generation")
    if USE_TELETHON and not TELEGRAM_API_ID:
        missing.append("TELEGRAM_API_ID")
    if USE_TELETHON and not TELEGRAM_API_HASH:
        missing.append("TELEGRAM_API_HASH")
    if missing:
        raise RuntimeError("Missing required environment variables: " + ", ".join(missing))
