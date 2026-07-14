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
Quyidagi matnni Telegram kanali uchun qisqa, aniq va tabiiy ikki tilli postga aylantir: avval o'zbekcha, keyin ruscha.
Qoidalar:
- Faktlarni o'zgartirma, taxmin yoki qo'shimcha maslahat qo'shma
- O'zbekcha va ruscha matnlar mazmunan bir xil bo'lsin
- Har bir tilda sarlavha 80 belgidan oshmasin
- Har bir tilda body 1-2 qisqa gap bo'lsin, ortiqcha kontekst yozma
- Har bir tilda xulosa 1 ta juda qisqa va aniq gap bo'lsin
- Quyidagi post turi qoidasiga qat'iy amal qil: {ending_rule}
- O'zbek tili lotin alifbosida bo'lsin
- Rus tili tabiiy, qisqa va professional bo'lsin
- Moliyaviy atamalarni ikkala tilda to'g'ri va tushunarli tarjima qil
- Faqat JSON formatida qaytargin:
{{
  "title": "...",
  "body": "...",
  "summary": "...",
  "market_impact": "...",
  "title_ru": "...",
  "body_ru": "...",
  "summary_ru": "...",
  "market_impact_ru": "..."
}}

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
    request_kwargs = {
        "model": OPENAI_MODEL,
        "messages": [
            {
                "role": "user",
                "content": TRANSLATION_PROMPT.format(
                    ending_rule=_ending_rule(news),
                    news_text=news.raw_text[:5000],
                ),
            }
        ],
        "response_format": {"type": "json_object"},
    }
    if not _uses_reasoning_defaults(OPENAI_MODEL):
        request_kwargs["temperature"] = 0.3

    response = await client.chat.completions.create(**request_kwargs)
    content = response.choices[0].message.content or "{}"
    payload = json.loads(content)
    return TranslatedNews(
        title=str(payload.get("title") or news.title_en).strip(),
        body=str(payload.get("body") or news.description).strip(),
        summary=str(payload.get("summary") or "").strip(),
        market_impact=str(payload.get("market_impact") or "").strip(),
        title_ru=str(payload.get("title_ru") or "").strip(),
        body_ru=str(payload.get("body_ru") or "").strip(),
        summary_ru=str(payload.get("summary_ru") or "").strip(),
        market_impact_ru=str(payload.get("market_impact_ru") or "").strip(),
    )


def _ending_rule(news: NewsArticle) -> str:
    if news.source_type == "literacy":
        return (
            "bu moliyaviy savodxonlik posti, summary va summary_ru qisqa xulosa bo'lsin, "
            "market_impact va market_impact_ru esa bo'sh string bo'lsin"
        )
    return (
        "bu news posti, summary va summary_ru qisqa xabar xulosasi bo'lsin; "
        "market_impact va market_impact_ru 1 ta qisqa gap bo'lsin: bozor kayfiyati, risk, "
        "aksiyalar/crypto/dollar/oltin/neft yoki iqtisodiy holatga ehtimoliy ta'sirini yoz; "
        "buy/sell maslahat bermagin"
    )


def _uses_reasoning_defaults(model: str) -> bool:
    return model.strip().lower().startswith(("gpt-5", "o3", "o4"))


async def _translate_google(news: NewsArticle) -> TranslatedNews:
    def do_translate() -> TranslatedNews:
        body_source = news.description or news.title_en
        uz_translator = GoogleTranslator(source="auto", target="uzbek")
        ru_translator = GoogleTranslator(source="auto", target="russian")
        title = uz_translator.translate(news.title_en[:1000]) or news.title_en
        body = uz_translator.translate(body_source[:4500]) or body_source
        title_ru = ru_translator.translate(news.title_en[:1000]) or news.title_en
        body_ru = ru_translator.translate(body_source[:4500]) or body_source
        return TranslatedNews(
            title=title,
            body=body,
            summary="",
            market_impact="",
            title_ru=title_ru,
            body_ru=body_ru,
            summary_ru="",
            market_impact_ru="",
        )

    try:
        return await asyncio.to_thread(do_translate)
    except Exception:
        logger.exception("GoogleTranslator failed.")
        raise
