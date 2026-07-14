from __future__ import annotations

import base64
import hashlib
import logging
from pathlib import Path
from urllib.parse import urlparse

import httpx
from openai import AsyncOpenAI

from config import (
    GENERATED_MEDIA_DIR,
    GENERATE_IMAGE_IF_MISSING,
    HTTP_TIMEOUT,
    HTTP_USER_AGENT,
    OPENAI_API_KEY,
    OPENAI_IMAGE_MODEL,
    OPENAI_IMAGE_QUALITY,
    OPENAI_IMAGE_SIZE,
)
from models import NewsArticle, TranslatedNews
from processor.formatter import LABEL_MAP, LITERACY_TOPICS, primary_topic

logger = logging.getLogger(__name__)

IMAGE_PROMPT_VERSION = "natural-finance-photo-v2"
LITERACY_SOURCE_TYPES = {
    "literacy",
    "financial_literacy",
    "lesson",
    "lessons",
    "savodxonlik",
    "web",
}


async def ensure_post_image(
    news: NewsArticle,
    translated: TranslatedNews,
    *,
    force_generated: bool = False,
) -> bool:
    prefer_generated = _is_literacy_post(news)
    if _has_usable_photo(news) and not (force_generated or prefer_generated):
        return True
    if not _can_generate_image():
        return _has_usable_photo(news)

    if await _attach_generated_image(news, translated):
        return True
    if force_generated:
        return False
    return _has_usable_photo(news)


async def attach_generated_image_if_missing(
    news: NewsArticle,
    translated: TranslatedNews,
) -> bool:
    return await ensure_post_image(news, translated)


async def attach_remote_image(news: NewsArticle) -> bool:
    if not news.image_url:
        return False
    image_path = _remote_image_path(news, news.image_url)
    try:
        if image_path.exists() and image_path.stat().st_size > 0:
            _attach_image(news, image_path)
            return True
        image_path.parent.mkdir(parents=True, exist_ok=True)
        if await _download_image(news.image_url, image_path):
            _attach_image(news, image_path)
            return True
    except Exception as exc:
        logger.warning(
            "Remote image download fallback skipped source=%s image=%s error=%s",
            news.source,
            news.image_url,
            exc,
        )
    return False


async def _attach_generated_image(
    news: NewsArticle,
    translated: TranslatedNews,
) -> bool:
    prompt = _build_image_prompt(news, translated)
    image_path = GENERATED_MEDIA_DIR / f"{_image_key(news, prompt)}.png"
    try:
        if image_path.exists() and image_path.stat().st_size > 0:
            _attach_image(news, image_path)
            return True

        GENERATED_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        response = await _generate_image(client, prompt)
        image = response.data[0] if response.data else None
        if image is None:
            return False

        if getattr(image, "b64_json", None):
            image_path.write_bytes(base64.b64decode(image.b64_json))
            _attach_image(news, image_path)
            return True

        image_url = str(getattr(image, "url", "") or "")
        if image_url and await _download_image(image_url, image_path):
            _attach_image(news, image_path)
            return True
    except Exception as exc:
        logger.warning(
            "Generated image skipped source=%s title=%s error=%s",
            news.source,
            news.title_en[:80],
            exc,
        )
    return False


async def _generate_image(client: AsyncOpenAI, prompt: str):
    image_model = OPENAI_IMAGE_MODEL.lower()
    base_kwargs = {
        "model": OPENAI_IMAGE_MODEL,
        "prompt": prompt,
        "n": 1,
        "size": OPENAI_IMAGE_SIZE,
    }
    quality = _image_quality_for_model(OPENAI_IMAGE_MODEL, OPENAI_IMAGE_QUALITY)
    if quality:
        base_kwargs["quality"] = quality

    if image_model.startswith("gpt-image"):
        return await client.images.generate(**base_kwargs)

    if image_model == "dall-e-3":
        base_kwargs["style"] = "natural"

    try:
        return await client.images.generate(
            **base_kwargs,
            response_format="b64_json",
        )
    except Exception as exc:
        logger.info(
            "Image b64 generation failed, retrying with URL response. error=%s",
            exc,
        )
        return await client.images.generate(
            **base_kwargs,
        )


def _image_quality_for_model(model: str, quality: str) -> str:
    normalized_model = model.strip().lower()
    normalized_quality = quality.strip().lower()
    if not normalized_quality:
        return ""
    if normalized_model.startswith("gpt-image"):
        aliases = {"standard": "medium", "hd": "high"}
        normalized_quality = aliases.get(normalized_quality, normalized_quality)
        return normalized_quality if normalized_quality in {"low", "medium", "high", "auto"} else "high"
    aliases = {"low": "standard", "medium": "standard", "high": "hd", "auto": "standard"}
    return aliases.get(normalized_quality, normalized_quality)


def _can_generate_image() -> bool:
    return bool(GENERATE_IMAGE_IF_MISSING and OPENAI_API_KEY)


def _has_usable_photo(news: NewsArticle) -> bool:
    if news.media_path:
        path = Path(news.media_path)
        media_type = news.media_type or _media_type_from_path(path)
        if media_type == "photo" and path.exists() and path.stat().st_size > 0:
            return True
    return bool(news.image_url)


def _attach_image(news: NewsArticle, image_path: Path) -> None:
    news.media_path = str(image_path)
    news.media_type = "photo"


def _remote_image_path(news: NewsArticle, image_url: str) -> Path:
    suffix = Path(urlparse(image_url).path).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"
    raw = f"{news.content_hash or news.title_en}|{image_url}"
    return GENERATED_MEDIA_DIR / f"remote_{hashlib.sha1(raw.encode('utf-8')).hexdigest()}{suffix}"


async def _download_image(image_url: str, image_path: Path) -> bool:
    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": HTTP_USER_AGENT},
    ) as client:
        response = await client.get(image_url)
        response.raise_for_status()
        image_path.write_bytes(response.content)
    return image_path.exists() and image_path.stat().st_size > 0


def _build_image_prompt(news: NewsArticle, translated: TranslatedNews) -> str:
    is_literacy = _is_literacy_post(news)
    topic = _image_topic(news)
    topic_label = LABEL_MAP.get(
        topic,
        "Moliyaviy savodxonlik: asoslar" if is_literacy else "Moliyaviy yangilik",
    )
    title = " ".join((translated.title or news.title_en).split())[:140]
    body = " ".join((translated.summary or translated.body or news.description).split())[:260]
    scene = _natural_scene(topic, is_literacy)
    post_kind = "financial literacy Telegram lesson" if is_literacy else "finance Telegram news post"
    literacy_rules = (
        "Keep the scene practical and educational: ordinary personal budgeting, saving, bills, bank cards, notebooks, calculators, phones, or paperwork. "
        "Do not use trading floors, luxury wealth, piles of gold, crypto coins, Wall Street visuals, or dramatic market-crash imagery. "
        if is_literacy
        else ""
    )
    return (
        f"Create one natural photorealistic editorial camera photo for a {post_kind}. "
        "It must look like a real candid photograph taken with a phone or 35mm camera, not an illustration, not a 3D render, not vector art, not a poster, and not an infographic. "
        "Use natural daylight or soft indoor light, realistic materials, everyday objects, slight lived-in imperfections, and believable depth of field. "
        "Show only a single coherent real-life scene. Any documents, phone screens, calculators, cards, or charts must be blurred or unreadable. "
        "No visible text, no readable numbers, no watermark, no logos, no brand names, no famous people, no identifiable faces. "
        f"{literacy_rules}"
        "Avoid floating symbols, glowing coins, oversized money stacks, cartoon style, glossy AI look, surreal elements, and exaggerated stock-photo poses. "
        f"Scene: {scene}. "
        f"Topic: {topic_label}. "
        f"Headline context: {title}. "
        f"Short context: {body}."
    )


def _natural_scene(topic: str, is_literacy: bool) -> str:
    if is_literacy:
        return {
            "asoslar": "hands sorting a small amount of cash, a bank card, and a plain notebook on an ordinary kitchen table",
            "byudjet": "a household budget notebook, receipts, a pen, and a calculator on a modest desk in natural light",
            "jamgarma": "hands placing a few banknotes into a simple glass savings jar beside a phone and notebook",
            "kredit": "loan paperwork, a calculator, and a bank card arranged on a tidy real office desk",
            "qarz": "utility bills, repayment notes, and a calculator photographed from above on a lived-in table",
            "investitsiya": "a laptop with a blurred simple line chart, a notebook, and a pen in a calm home office",
            "sugurta": "insurance paperwork, house keys, and a pen on a clean wooden table with soft daylight",
            "pensiya": "long-term planning documents, glasses, and a notebook near a window in natural light",
            "soliq": "tax paperwork, a calculator, and organized receipts on a realistic desk",
            "xavf": "a phone with an intentionally blurred security screen beside a wallet and notebook on a desk",
        }.get(topic, "ordinary personal finance planning materials on a real home desk")

    return {
        "crypto": "a laptop with a blurred market chart, a hardware wallet, and natural desk lighting",
        "aksiya": "a newsroom desk with a laptop showing a blurred stock chart and financial papers",
        "dollar": "U.S. dollar banknotes, a notebook, and macroeconomic notes on a desk",
        "iqtisodiyot": "a real business district street scene with people and market activity, faces not identifiable",
        "neft": "an industrial energy facility or oil pump photographed in realistic daylight",
        "oltin": "gold bars or jewelry on a trading desk with a blurred market screen in the background",
    }.get(topic, "a realistic finance newsroom desk with market notes and a laptop")


def _media_type_from_path(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        return "photo"
    if suffix in {".mp4", ".mov", ".m4v", ".webm"}:
        return "video"
    return ""


def _image_topic(news: NewsArticle) -> str:
    topics = news.topics or ([news.topic] if news.topic else [])
    if _is_literacy_post(news):
        literacy_topics = [topic for topic in topics if topic in LITERACY_TOPICS]
        return primary_topic(literacy_topics or ["asoslar"])
    return primary_topic(topics)


def _is_literacy_post(news: NewsArticle) -> bool:
    source_type = (news.source_type or "").strip().lower().replace("-", "_")
    if source_type in LITERACY_SOURCE_TYPES:
        return True
    topics = set(news.topics or ([news.topic] if news.topic else []))
    return bool(topics & LITERACY_TOPICS)


def _image_key(news: NewsArticle, prompt: str) -> str:
    raw = news.content_hash or f"{news.source}|{news.title_en}"
    cache_key = f"{IMAGE_PROMPT_VERSION}|{raw}|{prompt}"
    return hashlib.sha1(cache_key.encode("utf-8")).hexdigest()
