"""
NEXORA GUILD — AI Yordamchi Modul
==================================
OpenAI GPT API orqali mijoz buyurtma tavsifini tahlil qilib,
taxminiy narx, muddat va mos mutaxassislik bo'yicha tavsiya beradi.

Ishlatish:
    from ai_helper import get_order_suggestion
    suggestion = await get_order_suggestion(service="🤖 Telegram bot", description="...")
"""

import json
import logging

import aiohttp

import config

logger = logging.getLogger(__name__)

OPENAI_API_URL = "https://api.openai.com/v1/chat/completions"

SYSTEM_PROMPT = (
    "Sen Nexora Guild platformasining AI yordamchisisan. Mijoz yozgan buyurtma "
    "tavsifini tahlil qilib, quyidagi JSON formatda javob ber (faqat JSON, boshqa hech narsa yozma):\n"
    '{"price_range": "taxminiy narx oralig\'i (masalan \'$100 - $300\')", '
    '"duration": "taxminiy muddat (masalan \'5-7 kun\')", '
    '"specialty": "eng mos mutaxassislik (masalan \'Python Developer\')", '
    '"summary": "2-3 gapli qisqa tahlil va tavsiya, o\'zbek tilida, do\'stona ohangda"}'
)


async def get_order_suggestion(service: str, description: str) -> dict | None:
    """OpenAI orqali buyurtma haqida AI tavsiya oladi.
    Xato bo'lsa yoki API key sozlanmagan bo'lsa None qaytaradi."""

    if not config.AI_ASSISTANT_ENABLED:
        return None
    if not config.OPENAI_API_KEY or config.OPENAI_API_KEY == "SIZNING_OPENAI_API_KEYINGIZ":
        logger.warning("OPENAI_API_KEY sozlanmagan — AI yordamchi o'tkazib yuborildi.")
        return None

    user_prompt = f"Xizmat turi: {service}\nMijoz tavsifi: {description}"

    payload = {
        "model": config.OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "max_tokens": 300,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {config.OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                OPENAI_API_URL, json=payload, headers=headers,
                timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    logger.warning(f"OpenAI API xato: {resp.status} — {body[:300]}")
                    return None
                data = await resp.json()

        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return {
            "price_range": parsed.get("price_range", "—"),
            "duration": parsed.get("duration", "—"),
            "specialty": parsed.get("specialty", "—"),
            "summary": parsed.get("summary", ""),
        }

    except Exception as e:
        logger.warning(f"AI tavsiya olishda xato: {e}")
        return None


def format_suggestion_text(suggestion: dict, header: str) -> str:
    """AI tavsiyasini chiroyli matn ko'rinishida formatlaydi."""
    return (
        f"{header}\n\n"
        f"💰 Taxminiy narx: <b>{suggestion['price_range']}</b>\n"
        f"⏱ Taxminiy muddat: <b>{suggestion['duration']}</b>\n"
        f"💼 Mos mutaxassislik: <b>{suggestion['specialty']}</b>\n\n"
        f"📝 {suggestion['summary']}"
    )