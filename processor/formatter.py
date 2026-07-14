from __future__ import annotations

import html
from models import NewsArticle, TranslatedNews

LITERACY_TOPIC_KEYWORDS = {
    "asoslar": [
        "financial literacy",
        "personal finance",
        "money basics",
        "money management",
        "financial education",
        "financial capability",
        "income",
        "expenses",
        "cash flow",
        "needs and wants",
        "net worth",
    ],
    "byudjet": [
        "budget",
        "budgeting",
        "spending plan",
        "track spending",
        "expenses",
        "monthly spending",
        "50/30/20",
    ],
    "jamgarma": [
        "saving",
        "savings",
        "save money",
        "emergency fund",
        "rainy day fund",
        "compound interest",
        "interest",
        "savings account",
    ],
    "kredit": [
        "credit",
        "credit score",
        "credit report",
        "credit card",
        "fico",
        "borrow",
        "loan",
    ],
    "qarz": [
        "debt",
        "debt payoff",
        "debt management",
        "student loan",
        "mortgage",
        "auto loan",
        "interest rate",
    ],
    "investitsiya": [
        "investing",
        "investment",
        "investor",
        "stocks",
        "bonds",
        "mutual fund",
        "etf",
        "portfolio",
        "diversification",
        "risk tolerance",
    ],
    "sugurta": ["insurance", "coverage", "deductible", "premium", "policy"],
    "pensiya": [
        "retirement",
        "retirement plan",
        "401(k)",
        "ira",
        "pension",
        "long-term goals",
    ],
    "soliq": ["tax", "taxes", "tax return", "withholding", "irs"],
    "xavf": [
        "risk",
        "scam",
        "fraud",
        "identity theft",
        "consumer protection",
        "protect your money",
    ],
}

NEWS_TOPIC_KEYWORDS = {
    "crypto": [
        "bitcoin",
        "ethereum",
        "crypto",
        "btc",
        "eth",
        "blockchain",
        "binance",
        "coinbase",
        "крипто",
        "биткоин",
        "kripto",
    ],
    "aksiya": [
        "stock",
        "stocks",
        "shares",
        "equity",
        "nasdaq",
        "s&p",
        "dow jones",
        "earnings",
        "revenue",
        "profit",
        "ipo",
        "market cap",
        "акции",
        "акция",
        "рынок акций",
        "aksiy",
        "birja",
    ],
    "dollar": [
        "dollar",
        "usd",
        "fed",
        "federal reserve",
        "interest rate",
        "inflation",
        "cpi",
        "monetary policy",
        "ставк",
        "инфляц",
        "фрс",
        "доллар",
        "foiz stavk",
        "inflyats",
    ],
    "iqtisodiyot": [
        "economy",
        "economic",
        "finance",
        "financial",
        "bank",
        "banking",
        "investment",
        "investor",
        "gdp",
        "recession",
        "growth",
        "trade",
        "tariff",
        "unemployment",
        "jobs report",
        "imf",
        "world bank",
        "эконом",
        "финанс",
        "банк",
        "инвест",
        "бирж",
        "облигац",
        "рубл",
        "рецесс",
        "торгов",
        "iqtisod",
        "moliya",
        "bank",
        "invest",
        "savdo",
    ],
    "neft": ["oil", "opec", "crude", "brent", "energy", "gas price", "нефть", "opec", "neft"],
    "oltin": ["gold", "silver", "commodity", "xau", "золото", "oltin"],
}

ALLOWED_TOPICS = {**LITERACY_TOPIC_KEYWORDS, **NEWS_TOPIC_KEYWORDS}
LITERACY_TOPICS = set(LITERACY_TOPIC_KEYWORDS)
NEWS_TOPICS = set(NEWS_TOPIC_KEYWORDS)

BANNED_KEYWORDS = [
    "forex",
    "foreign exchange",
    "fx trading",
    "currency trading",
    "currency market",
    "currency pair",
    "eur/usd",
    "gbp/usd",
    "exchange rate",
    "currency exchange",
    "valyuta",
    "valyuta kursi",
    "валюта курси",
    "обменный курс",
    "usd/uzs",
    "usd/rub",
    "usd/eur",
    "pip",
    "spread",
    "metatrader",
    "mt4",
    "mt5",
    "leverage",
    "broker",
    "trading signal",
    "price prediction",
    "casino",
    "gambling",
]

HASHTAG_MAP = {
    "asoslar": "#moliyaviy_savodxonlik #moliya",
    "byudjet": "#byudjet #pul_boshqaruvi",
    "jamgarma": "#jamgarma #moliya",
    "kredit": "#kredit #moliyaviy_savodxonlik",
    "qarz": "#qarz #pul_boshqaruvi",
    "investitsiya": "#investitsiya #moliya",
    "sugurta": "#sugurta #moliya",
    "pensiya": "#pensiya #kelajak_reja",
    "soliq": "#soliq #moliya",
    "xavf": "#xavfsizlik #moliya",
    "crypto": "#crypto #kripto #moliya",
    "aksiya": "#aksiya #birja #moliya",
    "dollar": "#dollar #fed #moliya",
    "iqtisodiyot": "#iqtisodiyot #moliya",
    "neft": "#neft #energetika",
    "oltin": "#oltin #moliya",
}

FLAG_MAP = {
    "asoslar": "📘",
    "byudjet": "🧾",
    "jamgarma": "💰",
    "kredit": "💳",
    "qarz": "📉",
    "investitsiya": "📈",
    "sugurta": "🛡",
    "pensiya": "🌱",
    "soliq": "🧮",
    "xavf": "🔐",
    "crypto": "🪙",
    "aksiya": "📈",
    "dollar": "💵",
    "iqtisodiyot": "🌐",
    "neft": "🛢",
    "oltin": "🥇",
}

LABEL_MAP = {
    "asoslar": "Moliyaviy savodxonlik: asoslar",
    "byudjet": "Moliyaviy savodxonlik: byudjet",
    "jamgarma": "Moliyaviy savodxonlik: jamg'arma",
    "kredit": "Moliyaviy savodxonlik: kredit",
    "qarz": "Moliyaviy savodxonlik: qarz",
    "investitsiya": "Moliyaviy savodxonlik: investitsiya",
    "sugurta": "Moliyaviy savodxonlik: sug'urta",
    "pensiya": "Moliyaviy savodxonlik: pensiya",
    "soliq": "Moliyaviy savodxonlik: soliq",
    "xavf": "Moliyaviy savodxonlik: xavfsizlik",
    "crypto": "Kripto yangilik",
    "aksiya": "Aksiya bozori",
    "dollar": "Dollar va Fed",
    "iqtisodiyot": "Iqtisodiy yangilik",
    "neft": "Neft va energetika",
    "oltin": "Oltin va tovarlar",
}

NEWS_MARKET_IMPACT_MAP = {
    "crypto": "Kripto aktivlarda risk ishtahasi va qisqa muddatli kayfiyat o'zgarishi mumkin.",
    "aksiya": "Aksiya bozorida investor kayfiyati va sektorlar bo'yicha harakat kuchayishi mumkin.",
    "dollar": "Dollar, obligatsiyalar va foiz stavkalari bo'yicha kutilmalarga ta'sir qilishi mumkin.",
    "iqtisodiyot": "Bozor ishtirokchilari iqtisodiy o'sish va risklarni qayta baholashi mumkin.",
    "neft": "Energetika sektori va inflyatsiya kutilmalariga qisqa muddatli ta'sir qilishi mumkin.",
    "oltin": "Himoya aktivlariga talab va riskdan qochish kayfiyatiga ta'sir qilishi mumkin.",
}

LITERACY_CONCLUSION_MAP = {
    "asoslar": "Pulni boshqarishda asosiy qoida - daromad, xarajat va maqsadlarni aniq ko'rib borish.",
    "byudjet": "Oddiy byudjet odati xarajatni nazorat qilish va ortiqcha sarfni kamaytirishga yordam beradi.",
    "jamgarma": "Kichik bo'lsa ham muntazam jamg'arish moliyaviy xavfsizlikni kuchaytiradi.",
    "kredit": "Kreditni olishdan oldin to'lov qobiliyati va foiz xarajatini aniq hisoblash kerak.",
    "qarz": "Qarzlar reja bilan yopilsa, shaxsiy moliyaviy bosim kamayadi.",
    "investitsiya": "Investitsiyada shoshilmaslik, diversifikatsiya va uzoq muddatli reja muhim.",
    "sugurta": "Sug'urta kutilmagan xarajatlarda moliyaviy himoya beradi.",
    "pensiya": "Pensiya rejasi qancha erta boshlansa, uzoq muddatli natija shuncha barqaror bo'ladi.",
    "soliq": "Soliq majburiyatlarini oldindan bilish pul oqimini to'g'ri rejalashga yordam beradi.",
    "xavf": "Shubhali takliflarni tekshirish va shaxsiy ma'lumotni himoya qilish pulni asrashning muhim qismidir.",
}

DEFAULT_NEWS_MARKET_IMPACT = (
    "Bozor kayfiyati va risklarga munosabat qisqa muddatda o'zgarishi mumkin."
)
DEFAULT_LITERACY_CONCLUSION = "Asosiy maqsad - pulni ongli boshqarish va moliyaviy qarorlarni reja bilan qabul qilish."
DEFAULT_NEWS_CONCLUSION_RU = "Новость может краткосрочно повлиять на настроение рынка и оценку рисков."
DEFAULT_LITERACY_CONCLUSION_RU = "Главное - управлять деньгами осознанно и принимать финансовые решения по плану."


def detect_topics(text: str) -> list[str]:
    return _detect_topics(text, ALLOWED_TOPICS)


def detect_literacy_topics(text: str) -> list[str]:
    return _detect_topics(text, LITERACY_TOPIC_KEYWORDS)


def detect_news_topics(text: str) -> list[str]:
    return _detect_topics(text, NEWS_TOPIC_KEYWORDS)


def _detect_topics(text: str, keyword_map: dict[str, list[str]]) -> list[str]:
    haystack = text.lower()
    if contains_banned_keywords(text):
        return []

    matched: list[str] = []
    for topic, keywords in keyword_map.items():
        if any(keyword in haystack for keyword in keywords):
            matched.append(topic)
    return matched


def contains_banned_keywords(text: str) -> bool:
    haystack = text.lower()
    return any(keyword in haystack for keyword in BANNED_KEYWORDS)


def primary_topic(topics: list[str]) -> str:
    if not topics:
        return "iqtisodiyot"
    if topics[0] == "asoslar" and len(topics) > 1:
        return topics[1]
    return topics[0]


def format_post(translated: TranslatedNews, news: NewsArticle) -> str:
    topics = news.topics or ([news.topic] if news.topic else [])
    if news.source_type == "literacy" and not topics:
        topics = ["asoslar"]
    topic = primary_topic(topics)
    hashtags = _hashtags(topics or [topic])

    title_uz = html.escape(_clip_text(translated.title or news.title_en, 82))
    title_ru = html.escape(_clip_text(translated.title_ru or translated.title or news.title_en, 82))
    conclusion_uz = html.escape(_post_conclusion_uz(translated, news, topic))
    conclusion_ru = html.escape(_post_conclusion_ru(translated, news, topic))

    for body_limit, sentence_limit in (
        (280, 2),
        (220, 1),
        (160, 1),
    ):
        body_uz = html.escape(
            _clean_body(translated.body or translated.summary, body_limit, sentence_limit)
        )
        body_ru = html.escape(
            _clean_body(
                translated.body_ru or translated.summary_ru or translated.body or translated.summary,
                body_limit,
                sentence_limit,
            )
        )
        post = _build_bilingual_post(
            title_uz=title_uz,
            body_uz=body_uz,
            conclusion_uz=conclusion_uz,
            title_ru=title_ru,
            body_ru=body_ru,
            conclusion_ru=conclusion_ru,
            hashtags=hashtags,
        )
        if len(post) <= 1000:
            return post
    return post


def _hashtags(topics: list[str]) -> str:
    tags: list[str] = []
    seen: set[str] = set()
    for topic in topics:
        for tag in HASHTAG_MAP.get(topic, "").split():
            if tag not in seen:
                tags.append(tag)
                seen.add(tag)
    return " ".join(tags) or "#moliyaviy_savodxonlik #moliya"


def _single_line(value: str) -> str:
    return " ".join(value.split()).strip()


def _clip_text(value: str, max_length: int) -> str:
    text = _single_line(value)
    if len(text) <= max_length:
        return text
    clipped = text[:max_length].rsplit(" ", maxsplit=1)[0].rstrip()
    return (clipped or text[:max_length].rstrip()) + "..."


def _clean_body(value: str, max_length: int = 620, max_sentences: int = 3) -> str:
    text = " ".join((value or "").split()).strip()
    sentences = _split_sentences(text)
    if sentences:
        text = " ".join(sentences[:max_sentences])
    if len(text) <= max_length:
        return text
    return text[:max_length].rsplit(" ", maxsplit=1)[0].rstrip() + "..."


def _post_conclusion_uz(translated: TranslatedNews, news: NewsArticle, topic: str) -> str:
    if news.source_type == "literacy":
        conclusion = _clean_conclusion(translated.summary)
        if not conclusion:
            conclusion = LITERACY_CONCLUSION_MAP.get(topic, DEFAULT_LITERACY_CONCLUSION)
        return conclusion
    summary = _clean_conclusion(translated.summary)
    if summary:
        return summary
    return _market_impact(translated, topic)


def _post_conclusion_ru(translated: TranslatedNews, news: NewsArticle, topic: str) -> str:
    if news.source_type == "literacy":
        conclusion = _clean_conclusion(translated.summary_ru)
        return conclusion or DEFAULT_LITERACY_CONCLUSION_RU
    summary = _clean_conclusion(translated.summary_ru)
    if summary:
        return summary
    impact = _clean_market_impact(getattr(translated, "market_impact_ru", ""))
    return impact or DEFAULT_NEWS_CONCLUSION_RU


def _market_impact(translated: TranslatedNews, topic: str) -> str:
    cleaned = _clean_market_impact(getattr(translated, "market_impact", ""))
    if cleaned:
        return cleaned
    return NEWS_MARKET_IMPACT_MAP.get(topic, DEFAULT_NEWS_MARKET_IMPACT)


def _clean_conclusion(value: str) -> str:
    text = _clean_body(value, max_length=180, max_sentences=1)
    for prefix in ("xulosa:", "qisqa xulosa:", "вывод:", "краткий вывод:", "итог:"):
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
            break
    if len(text) < 12:
        return ""
    if text[-1] not in ".!?":
        text += "."
    return text


def _clean_market_impact(value: str) -> str:
    text = _clean_body(value, max_length=180, max_sentences=1)
    for prefix in (
        "bozorga ta'siri:",
        "bozor ta'siri:",
        "bozor holatiga ta'siri:",
        "ta'siri:",
    ):
        if text.lower().startswith(prefix):
            text = text[len(prefix):].strip()
            break
    if len(text) < 12:
        return ""
    if text[-1] not in ".!?":
        text += "."
    return text


def _split_sentences(text: str) -> list[str]:
    if not text:
        return []
    parts: list[str] = []
    sentence = ""
    for char in text:
        sentence += char
        if char in ".!?":
            cleaned = sentence.strip()
            if cleaned:
                parts.append(cleaned)
            sentence = ""
    tail = sentence.strip()
    if tail:
        parts.append(tail)
    return parts


def _build_bilingual_post(
    *,
    title_uz: str,
    body_uz: str,
    conclusion_uz: str,
    title_ru: str,
    body_ru: str,
    conclusion_ru: str,
    hashtags: str,
) -> str:
    return (
        "🇺🇿 <b>UZ</b>\n"
        f"<b>{title_uz}</b>\n"
        f"{body_uz}\n"
        f"📌 <b>Xulosa:</b> {conclusion_uz}\n\n"
        "🇷🇺 <b>RU</b>\n"
        f"<b>{title_ru}</b>\n"
        f"{body_ru}\n"
        f"📌 <b>Вывод:</b> {conclusion_ru}\n\n"
        f"{hashtags}\n\n"
    ).strip()
