from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import Forbidden, TelegramError

from config import (
    CHANNEL_IDS,
    DAILY_POST_COUNT,
    POST_SCHEDULE,
    RANDOMIZE_DAILY_POST_SCHEDULE,
    REQUIRE_IMAGE_FOR_POSTS,
    TIMEZONE,
    build_default_post_schedule,
)
from database.db import cleanup_old_records, get_today_post_override
from models import NewsArticle, TranslatedNews
from processor import dedup, formatter, image_generator, translator
from scrapers import telegram_scraper, web_scraper

logger = logging.getLogger(__name__)
ACTIVE_POST_SCHEDULE = list(POST_SCHEDULE)

SOURCE_LABELS = {
    "literacy": "📘 Moliyaviy savodxonlik",
    "web_news": "🌐 Web yangilik",
    "telegram": "📣 Telegram kanallar",
    "smart": "🧠 Smart tanlov",
}


async def run_post_job(post_type: str, bot: Bot | None = None) -> bool:
    started_at = datetime.now().isoformat(timespec="seconds")
    news: NewsArticle | None = None
    try:
        logger.info("Post attempt started timestamp=%s source_type=%s", started_at, post_type)
        news = await _select_news_with_fallback(post_type)

        if not news:
            logger.warning("Post attempt skipped timestamp=%s source_type=%s reason=no_news", started_at, post_type)
            return False

        if await dedup.is_duplicate(news.content_hash):
            logger.info(
                "Post attempt skipped timestamp=%s source=%s topic=%s reason=duplicate title=%s",
                started_at,
                news.source,
                news.topic,
                news.title_en[:80],
            )
            return False

        translated = await translator.translate(news)
        has_image = await image_generator.ensure_post_image(news, translated)
        if REQUIRE_IMAGE_FOR_POSTS and not has_image:
            logger.warning(
                "Post attempt skipped timestamp=%s source=%s topic=%s reason=image_required title=%s",
                started_at,
                news.source,
                news.topic,
                news.title_en[:80],
            )
            return False
        formatted = formatter.format_post(translated, news)
        if bot is None:
            raise RuntimeError("Telegram bot instance is not available for posting.")

        sent_channels = await _send_to_channels(bot, formatted, news, translated)
        if not sent_channels:
            logger.warning(
                "Post attempt failed timestamp=%s source_type=%s reason=no_target_channel_sent",
                started_at,
                post_type,
            )
            return False

        await dedup.mark_as_posted(news)
        logger.info(
            "Post attempt succeeded timestamp=%s channels=%s source=%s topic=%s title=%s",
            started_at,
            ",".join(sent_channels),
            news.source,
            ",".join(news.topics) or news.topic,
            news.title_en[:80],
        )
        return True
    except Exception as exc:
        if isinstance(exc, Forbidden):
            logger.error(
                "Post attempt failed timestamp=%s source_type=%s reason=channel_permission error=%s. "
                "Botni target kanallarga admin qilib qo'shing va Post Messages ruxsatini yoqing.",
                started_at,
                post_type,
                exc,
            )
            return False
        logger.error(
            "Post attempt failed timestamp=%s source_type=%s error=%s",
            started_at,
            post_type,
            exc,
            exc_info=True,
        )
        return False
    finally:
        if news is not None:
            _cleanup_local_media(news)


async def _select_news_with_fallback(post_type: str):
    normalized_type = _normalize_post_type(post_type)
    if normalized_type == "smart":
        return await _select_smart_news()

    if normalized_type == "literacy":
        return await web_scraper.fetch_latest("literacy")

    if normalized_type == "web_news":
        news = await web_scraper.fetch_latest("web_news")
        if news:
            return news
        logger.warning("Web news source yielded no usable news. Falling back to Telegram sources.")
        return await telegram_scraper.fetch_latest()

    telegram_news = await telegram_scraper.fetch_latest()
    if telegram_news:
        return telegram_news

    logger.warning(
        "Telegram source yielded no usable news. Falling back to web news sources for this slot."
    )
    return await web_scraper.fetch_latest("web_news")


async def _select_smart_news() -> NewsArticle | None:
    order = _smart_source_order()
    logger.info("Smart post source order: %s", " -> ".join(order))
    for source_type in order:
        news = await _fetch_direct_source(source_type)
        if news:
            logger.info(
                "Smart post selected source_type=%s source=%s topic=%s title=%s",
                source_type,
                news.source,
                ",".join(news.topics) or news.topic,
                news.title_en[:80],
            )
            return news
        logger.info("Smart post source_type=%s yielded no usable news.", source_type)
    return None


def _smart_source_order(now: datetime | None = None) -> tuple[str, str, str]:
    tz = pytz.timezone(TIMEZONE)
    current = now.astimezone(tz) if now else datetime.now(tz)
    if current.weekday() >= 5:
        return ("literacy", "web_news", "telegram")
    orders = (
        ("telegram", "web_news", "literacy"),
        ("web_news", "telegram", "literacy"),
        ("telegram", "literacy", "web_news"),
    )
    return orders[current.timetuple().tm_yday % len(orders)]


async def _fetch_direct_source(source_type: str) -> NewsArticle | None:
    if source_type == "literacy":
        return await web_scraper.fetch_latest("literacy")
    if source_type == "web_news":
        return await web_scraper.fetch_latest("web_news")
    if source_type == "telegram":
        return await telegram_scraper.fetch_latest()
    return None


async def _send_to_channels(
    bot: Bot,
    text: str,
    news: NewsArticle,
    translated: TranslatedNews,
) -> list[str]:
    sent_channels: list[str] = []
    for channel_id in CHANNEL_IDS:
        try:
            await _send_single_channel_post(bot, channel_id, text, news, translated)
            sent_channels.append(channel_id)
        except Forbidden as exc:
            logger.warning(
                "Target channel skipped channel=%s reason=permission error=%s",
                channel_id,
                exc,
            )
        except TelegramError as exc:
            logger.warning(
                "Target channel skipped channel=%s reason=telegram_error error=%s",
                channel_id,
                exc,
            )
    return sent_channels


async def _send_single_channel_post(
    bot: Bot,
    channel_id: str,
    text: str,
    news: NewsArticle,
    translated: TranslatedNews,
) -> None:
    media_type, media_value, is_local = _post_media(news)
    if not media_type or not media_value:
        if REQUIRE_IMAGE_FOR_POSTS:
            raise RuntimeError("Image is required but no usable post media is attached.")
        await bot.send_message(
            chat_id=channel_id,
            text=text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return

    try:
        await _send_media_post(
            bot=bot,
            channel_id=channel_id,
            text=text,
            media_type=media_type,
            media_value=media_value,
            is_local=is_local,
        )
    except TelegramError as exc:
        if REQUIRE_IMAGE_FOR_POSTS:
            logger.warning(
                "Media delivery failed channel=%s media_type=%s media=%s error=%s. Trying local download or generated image fallback.",
                channel_id,
                media_type,
                media_value,
                exc,
            )
            if not is_local and media_type == "photo" and await image_generator.attach_remote_image(news):
                fallback_media = _post_media(news)
                if fallback_media[0] and fallback_media[1]:
                    await _send_media_post(
                        bot=bot,
                        channel_id=channel_id,
                        text=text,
                        media_type=fallback_media[0],
                        media_value=fallback_media[1],
                        is_local=fallback_media[2],
                    )
                    return
            if await image_generator.ensure_post_image(news, translated, force_generated=True):
                fallback_media = _post_media(news)
                if fallback_media[0] and fallback_media[1]:
                    await _send_media_post(
                        bot=bot,
                        channel_id=channel_id,
                        text=text,
                        media_type=fallback_media[0],
                        media_value=fallback_media[1],
                        is_local=fallback_media[2],
                    )
                    return
            raise

        logger.warning(
            "Media delivery failed channel=%s media_type=%s media=%s error=%s. Falling back to text-only post.",
            channel_id,
            media_type,
            media_value,
            exc,
        )
        await bot.send_message(
            chat_id=channel_id,
            text=text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )


async def _send_media_post(
    *,
    bot: Bot,
    channel_id: str,
    text: str,
    media_type: str,
    media_value: str,
    is_local: bool,
) -> None:
    caption = text if len(text) <= 1024 else None
    await _send_media(
        bot=bot,
        channel_id=channel_id,
        media_type=media_type,
        media_value=media_value,
        is_local=is_local,
        caption=caption,
    )
    if caption is None:
        await bot.send_message(
            chat_id=channel_id,
            text=text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )


async def _send_media(
    *,
    bot: Bot,
    channel_id: str,
    media_type: str,
    media_value: str,
    is_local: bool,
    caption: str | None,
) -> None:
    kwargs = {
        "chat_id": channel_id,
        "caption": caption,
        "parse_mode": ParseMode.HTML if caption else None,
    }
    if is_local:
        path = Path(media_value)
        with path.open("rb") as media_file:
            if media_type == "video":
                await bot.send_video(video=media_file, **kwargs)
            else:
                await bot.send_photo(photo=media_file, **kwargs)
        return

    if media_type == "video":
        await bot.send_video(video=media_value, **kwargs)
    else:
        await bot.send_photo(photo=media_value, **kwargs)


def _post_media(news: NewsArticle) -> tuple[str, str, bool]:
    if news.media_path:
        media_type = news.media_type or _media_type_from_path(news.media_path)
        if media_type in {"photo", "video"} and Path(news.media_path).exists():
            return media_type, news.media_path, True

    if news.media_type == "photo" and news.image_url:
        return "photo", news.image_url, False
    if news.image_url:
        return "photo", news.image_url, False
    if REQUIRE_IMAGE_FOR_POSTS:
        return "", "", False
    if news.media_type == "video" and news.video_url:
        return "video", news.video_url, False
    if news.video_url:
        return "video", news.video_url, False
    return "", "", False


def _media_type_from_path(path: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in {".mp4", ".mov", ".m4v", ".webm"}:
        return "video"
    if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        return "photo"
    return "photo"


def _cleanup_local_media(news: NewsArticle) -> None:
    if not news.media_path:
        return
    try:
        Path(news.media_path).unlink(missing_ok=True)
    except OSError as exc:
        logger.debug("Local media cleanup skipped path=%s error=%s", news.media_path, exc)


def _normalize_post_type(post_type: str) -> str:
    normalized = post_type.strip().lower().replace("-", "_")
    aliases = {
        "web": "literacy",
        "lesson": "literacy",
        "literacy": "literacy",
        "financial_literacy": "literacy",
        "web_news": "web_news",
        "news_web": "web_news",
        "news": "web_news",
        "telegram": "telegram",
        "tg": "telegram",
        "smart": "smart",
        "auto": "smart",
        "aqlli": "smart",
    }
    return aliases.get(normalized, "smart")


async def cleanup_job() -> None:
    deleted = await cleanup_old_records(days=30)
    logger.info("Dedup cleanup complete deleted_records=%s", deleted)


async def daily_schedule_refresh_job(
    scheduler: AsyncIOScheduler,
    bot: Bot | None = None,
) -> None:
    if not RANDOMIZE_DAILY_POST_SCHEDULE:
        return
    await apply_today_schedule_override(scheduler, bot, refresh_default=True)


def setup_scheduler(bot: Bot | None = None) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=pytz.timezone(TIMEZONE))
    _add_post_jobs(scheduler, bot, ACTIVE_POST_SCHEDULE)
    scheduler.add_job(
        cleanup_job,
        CronTrigger(hour=3, minute=0),
        id="cleanup_old_records",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    if RANDOMIZE_DAILY_POST_SCHEDULE:
        scheduler.add_job(
            daily_schedule_refresh_job,
            CronTrigger(hour=0, minute=5),
            args=[scheduler, bot],
            id="refresh_daily_post_schedule",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
    return scheduler


def _add_post_jobs(
    scheduler: AsyncIOScheduler,
    bot: Bot | None,
    schedule: list[tuple[str, str]],
) -> None:
    for time_str, post_type in schedule:
        hour, minute = time_str.split(":", maxsplit=1)
        scheduler.add_job(
            run_post_job,
            CronTrigger(hour=int(hour), minute=int(minute)),
            args=[post_type, bot],
            id=f"post_{time_str}",
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=900,
        )


async def apply_today_schedule_override(
    scheduler: AsyncIOScheduler,
    bot: Bot | None = None,
    count: int | None = None,
    *,
    refresh_default: bool = False,
) -> list[tuple[str, str]]:
    global ACTIVE_POST_SCHEDULE
    if count is None:
        count = await get_today_post_override(TIMEZONE)
    if count:
        ACTIVE_POST_SCHEDULE = generate_post_schedule(count)
    elif refresh_default and RANDOMIZE_DAILY_POST_SCHEDULE:
        ACTIVE_POST_SCHEDULE = generate_post_schedule(DAILY_POST_COUNT)
    else:
        ACTIVE_POST_SCHEDULE = list(POST_SCHEDULE)

    for job in list(scheduler.get_jobs()):
        if job.id.startswith("post_"):
            scheduler.remove_job(job.id)
    _add_post_jobs(scheduler, bot, ACTIVE_POST_SCHEDULE)
    logger.info("Post schedule updated:\n%s", format_schedule_message())
    return ACTIVE_POST_SCHEDULE


def generate_post_schedule(count: int) -> list[tuple[str, str]]:
    if count < 1 or count > 24:
        raise ValueError("Post count must be between 1 and 24.")
    return build_default_post_schedule(count)


def next_scheduled_post(now: datetime | None = None) -> tuple[str, str]:
    tz = pytz.timezone(TIMEZONE)
    current = now.astimezone(tz) if now else datetime.now(tz)
    upcoming: list[tuple[datetime, str, str]] = []
    for time_str, post_type in ACTIVE_POST_SCHEDULE:
        hour, minute = [int(part) for part in time_str.split(":", maxsplit=1)]
        run_at = current.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if run_at <= current:
            run_at += timedelta(days=1)
        upcoming.append((run_at, time_str, post_type))
    run_at, time_str, post_type = min(upcoming, key=lambda item: item[0])
    day_label = "bugun" if run_at.date() == current.date() else "ertaga"
    return f"{day_label} {time_str}", post_type


def format_schedule_message() -> str:
    lines = [
        "📅 Avtomatik post jadvali",
        f"🕒 Timezone: {TIMEZONE}",
        "",
    ]
    for index, (time_str, post_type) in enumerate(ACTIVE_POST_SCHEDULE, start=1):
        lines.append(f"{index}. 🕐 {time_str}  →  {SOURCE_LABELS.get(post_type, post_type)}")
    lines.extend(
        [
            "",
            f"✅ Bugungi reja: {len(ACTIVE_POST_SCHEDULE)} ta post",
            "🔁 Smart: manbalarni kun va mavjud kontentga qarab tanlaydi",
            "🖼 Rasm har bir post uchun majburiy; source rasm bo'lmasa OpenAI tabiiy foto yaratadi",
            "📌 Har bir postda UZ/RU qisqa xulosa yoziladi",
            "🚫 Duplicate va trading signal/forex mavzulari bloklanadi",
        ]
    )
    return "\n".join(lines)


def active_post_count() -> int:
    return len(ACTIVE_POST_SCHEDULE)
