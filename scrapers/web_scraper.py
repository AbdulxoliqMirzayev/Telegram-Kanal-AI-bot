from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from config import (
    FINANCIAL_LITERACY_WEB_SOURCES,
    HTTP_TIMEOUT,
    HTTP_USER_AGENT,
    NEWS_WEB_SOURCES,
)
from database import db
from models import NewsArticle
from processor.dedup import create_content_hash, is_duplicate
from processor.formatter import detect_literacy_topics, detect_news_topics

logger = logging.getLogger(__name__)

POSTS_PER_STAGE = 8
LESSON_STAGES: list[tuple[str, set[str]]] = [
    ("0-dan boshlash", {"asoslar", "byudjet"}),
    ("boshlang'ich", {"jamgarma", "kredit"}),
    ("o'rta", {"qarz", "sugurta"}),
    ("yuqori", {"investitsiya", "pensiya"}),
    ("pro", {"soliq", "xavf", "investitsiya"}),
]
LITERACY_TOPICS = set().union(*(topics for _label, topics in LESSON_STAGES))
FALLBACK_LITERACY_LESSONS: dict[str, list[tuple[str, str]]] = {
    "asoslar": [
        (
            "Know where your money goes",
            "A simple money plan starts with writing down monthly income, fixed expenses, flexible spending, and one clear financial goal.",
        ),
        (
            "Separate needs from wants",
            "Needs keep your life stable, while wants improve comfort. Checking this difference before spending helps protect your budget.",
        ),
    ],
    "byudjet": [
        (
            "Build a weekly spending limit",
            "A weekly limit makes a monthly budget easier to follow because small decisions are checked before they become large expenses.",
        ),
        (
            "Review your budget every Friday",
            "A short weekly review shows what went well, what was overspent, and what should be adjusted before the next week starts.",
        ),
    ],
    "jamgarma": [
        (
            "Start an emergency fund first",
            "Even a small emergency fund can reduce stress when medical costs, repairs, or income delays appear unexpectedly.",
        ),
        (
            "Save before you spend",
            "Moving a small amount to savings right after income arrives makes saving automatic and reduces the chance of spending it.",
        ),
    ],
    "kredit": [
        (
            "Check the real cost of credit",
            "Before taking a loan, compare the monthly payment, interest rate, fees, and total repayment amount, not only the approved limit.",
        ),
        (
            "Use credit only with a repayment plan",
            "Credit is safer when the payment date and source of repayment are clear before the purchase is made.",
        ),
    ],
    "qarz": [
        (
            "List debts from smallest to largest",
            "A written debt list with balances, rates, and due dates makes repayment decisions clearer and reduces missed payments.",
        ),
        (
            "Pay expensive debt first",
            "When possible, paying high-interest debt faster can reduce the total amount lost to interest over time.",
        ),
    ],
    "investitsiya": [
        (
            "Invest only after basic protection",
            "A budget, emergency fund, and low debt give a stronger base before taking investment risk.",
        ),
        (
            "Diversification reduces single risk",
            "Putting all money into one asset can be risky. A diversified plan spreads risk across different assets and time periods.",
        ),
    ],
    "sugurta": [
        (
            "Insurance protects the plan",
            "The purpose of insurance is not profit. It protects savings and income from costs that are too large to handle alone.",
        ),
    ],
    "pensiya": [
        (
            "Start long-term saving early",
            "Small regular contributions can become meaningful over many years because time gives saving and investing more room to grow.",
        ),
    ],
    "soliq": [
        (
            "Plan for taxes before spending",
            "Setting aside money for expected tax obligations helps avoid pressure when payment deadlines arrive.",
        ),
    ],
    "xavf": [
        (
            "Pause before financial promises",
            "Promises of fast, guaranteed profit should be checked carefully. Real financial decisions need time, facts, and risk awareness.",
        ),
    ],
}


async def fetch_latest(source_group: str = "literacy") -> NewsArticle | None:
    group = _normalize_source_group(source_group)
    sources = list(
        FINANCIAL_LITERACY_WEB_SOURCES
        if group == "literacy"
        else NEWS_WEB_SOURCES
    )
    if group == "literacy":
        random.shuffle(sources)
    lesson_post_count = await _lesson_post_count() if group == "literacy" else 0
    preferred_topics = (
        _preferred_topics_for_count(lesson_post_count)
        if group == "literacy"
        else set()
    )
    preferred_candidates: list[NewsArticle] = []
    fallback_candidates: list[NewsArticle] = []
    duplicate_candidates: list[NewsArticle] = []
    seen_hashes: set[str] = set()

    async with httpx.AsyncClient(
        timeout=HTTP_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": HTTP_USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
    ) as client:
        for source in sources:
            source_candidates = await _fetch_source_candidates(client, source, group)
            for candidate in source_candidates:
                key = candidate.content_hash or create_content_hash(candidate.title_en)
                if key in seen_hashes:
                    continue
                seen_hashes.add(key)
                if await is_duplicate(key):
                    if group == "literacy":
                        duplicate_candidates.append(candidate)
                    continue
                if group == "literacy" and preferred_topics & set(candidate.topics or [candidate.topic]):
                    preferred_candidates.append(candidate)
                    continue
                fallback_candidates.append(candidate)

    if group == "literacy":
        if preferred_candidates:
            return random.choice(preferred_candidates)
        if fallback_candidates:
            return random.choice(fallback_candidates)
        if duplicate_candidates:
            logger.info("No fresh literacy section found. Reusing web literacy source with a daily lesson hash.")
            return _daily_literacy_web_lesson(random.choice(duplicate_candidates))
        logger.info("No usable literacy web source found. Using built-in literacy lesson fallback.")
        return _fallback_literacy_lesson(lesson_post_count)

    if group == "web_news":
        fallback_candidates.sort(
            key=lambda item: item.published_at or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )
    return fallback_candidates[0] if fallback_candidates else None


async def _fetch_source_candidates(
    client: httpx.AsyncClient,
    source: dict[str, str],
    source_group: str,
) -> list[NewsArticle]:
    url = source["url"]
    source_name = source["type"].strip()
    for attempt in range(3):
        try:
            response = await client.get(url)
            response.raise_for_status()
            feed_articles = _articles_from_feed(response.text, url, source_name, source_group)
            if feed_articles:
                return feed_articles

            soup = BeautifulSoup(response.text, "lxml")
            articles: list[NewsArticle] = []
            source_page_article = _article_from_soup(soup, url, source_name, source_group)
            if source_page_article:
                articles.append(source_page_article)
                if source_group == "literacy" and _is_direct_lesson_path(urlparse(url).path):
                    articles.extend(_literacy_section_articles(soup, url, source_name))
                    return articles
            if source_group == "literacy":
                articles.extend(_literacy_section_articles(soup, url, source_name))

            urls = _extract_article_urls(soup, url)
            for article_url in urls[:6]:
                article = await _fetch_article(client, article_url, source_name, source_group)
                if article:
                    articles.append(article)
            return articles
        except Exception as exc:
            logger.warning(
                "Web source failed source=%s attempt=%s error=%s",
                source_name,
                attempt + 1,
                exc,
            )
            await asyncio.sleep(2**attempt)
    return []


async def _fetch_article(
    client: httpx.AsyncClient,
    url: str,
    source_name: str,
    source_group: str,
) -> NewsArticle | None:
    try:
        response = await client.get(url)
        response.raise_for_status()
    except Exception as exc:
        logger.debug("Article fetch skipped url=%s error=%s", url, exc)
        return None
    soup = BeautifulSoup(response.text, "lxml")
    return _article_from_soup(soup, url, source_name, source_group)


def _article_from_soup(
    soup: BeautifulSoup,
    url: str,
    source_name: str,
    source_group: str,
) -> NewsArticle | None:
    title = _first_meta(
        soup,
        ["og:title", "twitter:title"],
        ["headline"],
    ) or _first_text(soup, ["h1", "title"])
    description = _paragraph_summary(soup) or _first_meta(
        soup,
        ["og:description", "twitter:description", "description"],
        [],
    )
    published = _parse_datetime(
        _first_meta(
            soup,
            ["article:published_time", "datePublished", "pubdate"],
            ["datePublished"],
        )
    )

    title = _clean_title(title, source_name)
    description = _shorten_excerpt(description or "")
    if len(title) < 12:
        return None

    topics = _detect_topics_for_group(f"{title} {description}", source_group)
    if not topics:
        return None

    content_hash = create_content_hash(title)
    image_url, video_url = _media_from_soup(soup, url)
    return NewsArticle(
        title_en=title,
        description=description or title,
        source_name=source_name,
        source_type=source_group,
        source_url=url,
        published_at=published,
        topic=topics[0],
        topics=topics,
        content_hash=content_hash,
        image_url=image_url,
        video_url=video_url,
        media_type="video" if video_url else ("photo" if image_url else ""),
    )


def _literacy_section_articles(
    soup: BeautifulSoup,
    url: str,
    source_name: str,
) -> list[NewsArticle]:
    content = soup.select_one("article") or soup.select_one("main") or soup
    image_url, _video_url = _media_from_soup(soup, url)
    articles: list[NewsArticle] = []
    seen_titles: set[str] = set()

    for heading in content.find_all(["h2", "h3"]):
        title = _clean_section_heading(heading.get_text(" ", strip=True))
        if not title or title.lower() in seen_titles:
            continue
        description = _section_summary_after_heading(heading)
        if not description:
            continue
        topics = detect_literacy_topics(f"{title} {description}")
        if not topics:
            continue
        seen_titles.add(title.lower())
        section_url = f"{url}#{_section_slug(title)}"
        articles.append(
            NewsArticle(
                title_en=title,
                description=description,
                source_name=source_name,
                source_type="literacy",
                source_url=section_url,
                topic=topics[0],
                topics=topics,
                content_hash=create_content_hash(f"{section_url}|{title}"),
                image_url=image_url,
                media_type="photo" if image_url else "",
            )
        )
    return articles


def _articles_from_feed(
    text: str,
    base_url: str,
    source_name: str,
    source_group: str,
) -> list[NewsArticle]:
    if "<rss" not in text[:500].lower() and "<feed" not in text[:500].lower():
        return []

    soup = BeautifulSoup(text, "xml")
    entries = soup.find_all("item") or soup.find_all("entry")
    articles: list[NewsArticle] = []
    for entry in entries[:30]:
        title = _tag_text(entry, "title")
        link = _feed_link(entry, base_url)
        description = (
            _tag_text(entry, "description")
            or _tag_text(entry, "summary")
            or _tag_text(entry, "content")
            or title
        )
        published = _parse_datetime(
            _tag_text(entry, "pubDate")
            or _tag_text(entry, "published")
            or _tag_text(entry, "updated")
        )
        image_url, video_url = _feed_media(entry, base_url)
        article = _article_from_values(
            title=title,
            description=_strip_html(description),
            url=link,
            source_name=source_name,
            published=published,
            source_group=source_group,
            image_url=image_url,
            video_url=video_url,
        )
        if article:
            articles.append(article)
    return articles


def _article_from_values(
    *,
    title: str,
    description: str,
    url: str,
    source_name: str,
    published: datetime | None,
    source_group: str,
    image_url: str = "",
    video_url: str = "",
) -> NewsArticle | None:
    title = _clean_title(title, source_name)
    description = _shorten_excerpt(description or "")
    if len(title) < 12:
        return None

    topics = _detect_topics_for_group(f"{title} {description}", source_group)
    if not topics:
        return None

    return NewsArticle(
        title_en=title,
        description=description or title,
        source_name=source_name,
        source_type=source_group,
        source_url=url,
        published_at=published,
        topic=topics[0],
        topics=topics,
        content_hash=create_content_hash(title),
        image_url=image_url,
        video_url=video_url,
        media_type="video" if video_url else ("photo" if image_url else ""),
    )


def _tag_text(entry: BeautifulSoup, tag_name: str) -> str:
    tag = entry.find(tag_name)
    return tag.get_text(" ", strip=True) if tag else ""


def _strip_html(value: str) -> str:
    if "<" not in value or ">" not in value:
        return value.strip()
    return BeautifulSoup(value, "lxml").get_text(" ", strip=True)


def _feed_link(entry: BeautifulSoup, base_url: str) -> str:
    link = entry.find("link")
    if not link:
        return base_url
    href = link.get("href")
    if href:
        return urljoin(base_url, str(href))
    return urljoin(base_url, link.get_text(" ", strip=True))


def _feed_media(entry: BeautifulSoup, base_url: str) -> tuple[str, str]:
    image_url = ""
    video_url = ""
    for tag_name in ("media:content", "media:thumbnail", "enclosure"):
        for tag in entry.find_all(tag_name):
            media_url = _absolute_url(str(tag.get("url") or ""), base_url)
            if not media_url:
                continue
            media_type = str(tag.get("type") or "").lower()
            lowered_url = media_url.lower().split("?", maxsplit=1)[0]
            if (
                not video_url
                and (media_type.startswith("video/") or lowered_url.endswith((".mp4", ".mov", ".m4v")))
            ):
                video_url = media_url
                continue
            if (
                not image_url
                and (
                    media_type.startswith("image/")
                    or lowered_url.endswith((".jpg", ".jpeg", ".png", ".webp"))
                    or tag_name == "media:thumbnail"
                )
            ):
                image_url = media_url
    return image_url, video_url


def _media_from_soup(soup: BeautifulSoup, base_url: str) -> tuple[str, str]:
    image_url = _absolute_url(
        _first_meta(
            soup,
            ["og:image", "og:image:secure_url", "twitter:image"],
            ["image"],
        ),
        base_url,
    )
    video_url = _absolute_url(
        _first_meta(
            soup,
            ["og:video", "og:video:url", "og:video:secure_url", "twitter:player:stream"],
            [],
        ),
        base_url,
    )
    return image_url, video_url


def _absolute_url(value: str, base_url: str) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        return ""
    if cleaned.startswith("//"):
        return "https:" + cleaned
    return urljoin(base_url, cleaned)


def _extract_article_urls(soup: BeautifulSoup, base_url: str) -> list[str]:
    base_host = urlparse(base_url).netloc.replace("www.", "")
    urls: list[str] = []
    seen: set[str] = set()
    for link in soup.find_all("a", href=True):
        href = str(link.get("href", "")).strip()
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue
        absolute = urljoin(base_url, href).split("#", maxsplit=1)[0]
        parsed = urlparse(absolute)
        host = parsed.netloc.replace("www.", "")
        if host != base_host and not host.endswith(f".{base_host}"):
            continue
        if absolute in seen or not _looks_like_article(parsed.path):
            continue
        urls.append(absolute)
        seen.add(absolute)
    return urls


def _looks_like_article(path: str) -> bool:
    lowered = path.lower()
    if any(
        skip in lowered
        for skip in (
            "/video/",
            "/live-tv/",
            "/quotes/",
            "/calculators/",
            "/best/",
            "/best",
            "/reviews/",
            "/reviews",
            "/compare/",
            "/compare",
            "/apply",
            "/credit-cards",
        )
    ):
        return False
    return any(
        part in lowered
        for part in (
            "/news/",
            "/news-detail/",
            "/article/",
            "/business/",
            "/finance/",
            "/stock-market-news/",
            "/economy/",
            "/personal-finance",
            "/financial-literacy",
            "/introduction-investing",
            "/saving-budgeting",
            "/budgeting",
            "/saving",
            "/credit",
            "/debt",
            "/investing",
            "/retirement",
            "/insurance",
            "/tax",
            "/consumer-resource-center/money-smart",
            "/finance/learn",
        )
    )


def _is_direct_lesson_path(path: str) -> bool:
    segments = [part for part in path.split("/") if part]
    return len(segments) >= 3 or path.startswith("/finance/learn/")


def _clean_section_heading(value: str) -> str:
    cleaned = " ".join((value or "").split()).strip(" -:")
    if len(cleaned) < 12 or len(cleaned) > 120:
        return ""
    lowered = cleaned.lower()
    blocked = {
        "products & services",
        "understand finances",
        "featured resources",
        "additional links",
        "auxiliary header",
        "main navigation",
        "money smart news",
        "general investing",
        "managing debt",
        "simplifying credit",
        "related content",
        "most popular",
        "did you know?",
        "key takeaways",
        "meet moneynerd, your weekly news decoder",
        "you're our first priority. every time.",
    }
    if lowered in blocked:
        return ""
    if any(
        marker in lowered
        for marker in (
            "sign up",
            "advertiser disclosure",
            "privacy",
            "cookie",
            "popular",
            "related",
            "recommended",
        )
    ):
        return ""
    return cleaned


def _section_summary_after_heading(heading) -> str:
    chunks: list[str] = []
    for sibling in heading.next_siblings:
        name = getattr(sibling, "name", None)
        if name in {"h1", "h2", "h3"}:
            break
        if name is None:
            continue
        for tag in sibling.find_all(["p", "li"], recursive=True):
            text = tag.get_text(" ", strip=True)
            if _is_useful_paragraph(text):
                chunks.append(text)
            if len(chunks) >= 3:
                break
        if len(chunks) >= 3:
            break
    return _shorten_excerpt(" ".join(chunks), max_length=720)


def _section_slug(value: str) -> str:
    chars: list[str] = []
    previous_dash = False
    for char in value.lower():
        if char.isalnum():
            chars.append(char)
            previous_dash = False
        elif not previous_dash:
            chars.append("-")
            previous_dash = True
    return "".join(chars).strip("-")[:80] or "section"


def _first_meta(soup: BeautifulSoup, properties: list[str], itemprops: list[str]) -> str:
    for prop in properties:
        tag = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        if tag and tag.get("content"):
            return str(tag["content"]).strip()
    for prop in itemprops:
        tag = soup.find(attrs={"itemprop": prop})
        if tag:
            if tag.get("content"):
                return str(tag["content"]).strip()
            return tag.get_text(" ", strip=True)
    return ""


def _first_text(soup: BeautifulSoup, selectors: list[str]) -> str:
    for selector in selectors:
        tag = soup.select_one(selector)
        if tag:
            return tag.get_text(" ", strip=True)
    return ""


def _paragraph_summary(soup: BeautifulSoup) -> str:
    content = soup.select_one("article") or soup.select_one("main") or soup
    paragraphs = [
        paragraph.get_text(" ", strip=True)
        for paragraph in content.find_all("p")
        if _is_useful_paragraph(paragraph.get_text(" ", strip=True))
    ]
    return _shorten_excerpt(" ".join(paragraphs[:4]))


def _is_useful_paragraph(text: str) -> bool:
    cleaned = " ".join(text.split()).strip()
    lowered = cleaned.lower()
    if len(cleaned) < 50:
        return False
    return not any(
        marker in lowered
        for marker in (
            "cookie",
            "privacy policy",
            "terms of use",
            "all rights reserved",
            "subscribe",
            "advertisement",
            "sign up",
            "answer a few questions",
            "please make sure to enter",
        )
    )


def _shorten_excerpt(value: str, max_length: int = 900) -> str:
    text = " ".join((value or "").split()).strip()
    if len(text) <= max_length:
        return text
    clipped = text[:max_length].rsplit(" ", maxsplit=1)[0].rstrip()
    for separator in (". ", "! ", "? "):
        sentence_end = clipped.rfind(separator)
        if sentence_end >= 280:
            return clipped[: sentence_end + 1].strip()
    return clipped + "..."


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _clean_title(title: str, source_name: str) -> str:
    cleaned = " ".join((title or "").split())
    for separator in (" | ", " - "):
        suffix = f"{separator}{source_name}"
        if cleaned.lower().endswith(suffix.lower()):
            cleaned = cleaned[: -len(suffix)].strip()
    return cleaned


def _normalize_source_group(source_group: str) -> str:
    normalized = source_group.strip().lower().replace("-", "_")
    if normalized in {"news", "web_news", "news_web"}:
        return "web_news"
    return "literacy"


def _detect_topics_for_group(text: str, source_group: str) -> list[str]:
    if source_group == "web_news":
        return detect_news_topics(text)
    return detect_literacy_topics(text)


async def _lesson_post_count() -> int:
    rows = await db.fetchall("SELECT topic FROM posted_news")
    count = 0
    for row in rows:
        topics = {
            part.strip()
            for part in str(row.get("topic") or "").split(",")
            if part.strip()
        }
        if topics & LITERACY_TOPICS:
            count += 1
    return count


def _preferred_topics_for_count(post_count: int) -> set[str]:
    stage_index = min(post_count // POSTS_PER_STAGE, len(LESSON_STAGES) - 1)
    return LESSON_STAGES[stage_index][1]


def _fallback_literacy_lesson(post_count: int) -> NewsArticle:
    preferred_topics = _preferred_topics_for_count(post_count)
    topic_pool = [
        topic
        for topic in FALLBACK_LITERACY_LESSONS
        if topic in preferred_topics
    ] or list(FALLBACK_LITERACY_LESSONS)
    topic = random.choice(topic_pool)
    title, description = random.choice(FALLBACK_LITERACY_LESSONS[topic])
    now = datetime.now(timezone.utc)
    unique_key = f"{now.isoformat(timespec='seconds')}|{random.randrange(1_000_000)}"
    return NewsArticle(
        title_en=title,
        description=description,
        source_name="Financial literacy lesson",
        source_type="literacy",
        source_url="internal://financial-literacy",
        published_at=now,
        topic=topic,
        topics=[topic],
        content_hash=create_content_hash(f"literacy|{topic}|{title}|{unique_key}"),
    )


def _daily_literacy_web_lesson(article: NewsArticle) -> NewsArticle:
    now = datetime.now(timezone.utc)
    unique_key = f"{now.date().isoformat()}|{now.time().isoformat(timespec='seconds')}|{random.randrange(1_000_000)}"
    return NewsArticle(
        title_en=article.title_en,
        description=article.description,
        source_name=article.source_name,
        source_type="literacy",
        source_url=article.source_url,
        published_at=now,
        topic=article.topic,
        topics=article.topics,
        content_hash=create_content_hash(
            f"daily-literacy-web|{article.source_url}|{article.title_en}|{unique_key}"
        ),
        image_url=article.image_url,
        video_url=article.video_url,
        media_type=article.media_type,
    )
