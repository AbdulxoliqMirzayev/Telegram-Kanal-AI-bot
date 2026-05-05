from __future__ import annotations

import asyncio
import json
import logging

from deep_translator import GoogleTranslator
from openai import AsyncOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL
from models import NewsArticle, TranslatedNews

logger = logging.getLogger(__name__)

TRANSLATION_PROMPT = """
Sen professional o'zbek moliyaviy muharrir va tarjimonsan.
Quyidagi matnni Telegram kanali uchun qisqa, aniq va tabiiy o'zbekcha postga aylantir.
Qoidalar:
- Faktlarni o'zgartirma, taxmin yoki qo'shimcha maslahat qo'shma
- Sarlavha 90 belgidan oshmasin
- Body 2-3 gap bo'lsin, juda uzun kontekst yozma
- Summary 1 gaplik juda qisqa mazmun bo'lsin
- Quyidagi post turi qoidasiga qat'iy amal qil: {ending_rule}
- O'zbek tili lotin alifbosida, inson yozgandek sodda va tabiiy bo'lsin
- Moliyaviy atamalarni to'g'ri va tushunarli tarjima qil
- JSON formatida qaytargin: {{"title": "...", "body": "...", "summary": "...", "market_impact": "..."}}

Matn:
{news_text}
"""


async def translate(news: NewsArticle) -> TranslatedNews:
    if OPENAI_API_KEY:
        try:
            return await _translate_openai(news)
        except Exception:
            logger.exception("OpenAI translation failed; falling back to GoogleTranslator.")
    return await _translate_google(news)


async def _translate_openai(news: NewsArticle) -> TranslatedNews:
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)
    response = await client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {
                "role": "user",
                "content": TRANSLATION_PROMPT.format(
                    ending_rule=_ending_rule(news),
                    news_text=news.raw_text[:5000],
                ),
            }
        ],
        temperature=0.3,
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    payload = json.loads(content)
    return TranslatedNews(
        title=str(payload.get("title") or news.title_en).strip(),
        body=str(payload.get("body") or news.description).strip(),
        summary=str(payload.get("summary") or "").strip(),
        market_impact=str(payload.get("market_impact") or "").strip(),
    )


def _ending_rule(news: NewsArticle) -> str:
    if news.source_type == "literacy":
        return (
            "bu moliyaviy savodxonlik posti, summary qisqa xulosa bo'lsin, "
            "market_impact esa bo'sh string bo'lsin"
        )
    return (
        "bu news posti, market_impact 1 ta qisqa gap bo'lsin: bozor kayfiyati, risk, "
        "aksiyalar/crypto/dollar/oltin/neft yoki iqtisodiy holatga ehtimoliy ta'sirini yoz; "
        "buy/sell maslahat bermagin"
    )


async def _translate_google(news: NewsArticle) -> TranslatedNews:
    def do_translate() -> TranslatedNews:
        translator = GoogleTranslator(source="auto", target="uzbek")
        title = translator.translate(news.title_en[:1000]) or news.title_en
        body_source = news.description or news.title_en
        body = translator.translate(body_source[:4500]) or body_source
        return TranslatedNews(title=title, body=body, summary="", market_impact="")

    try:
        return await asyncio.to_thread(do_translate)
    except Exception:
        logger.exception("GoogleTranslator failed.")
        raise
