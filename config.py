"""
NEXORA GUILD — Bot Konfiguratsiyasi
====================================
Bu faylda botning asosiy sozlamalari joylashgan:
BOT_TOKEN, ADMIN_ID, CHANNEL_USERNAME va h.k.

MUHIM: Haqiqiy token va ID larni shu yerga yozing.
Production uchun .env fayl yoki Railway/Render Environment Variables
ishlatish tavsiya etiladi (xavfsizlik uchun).
"""

import os

# ==========================================================
# ASOSIY SOZLAMALAR
# ==========================================================

# Bot tokenini @BotFather dan oling
# Railway/Render da bu ENV variable orqali keladi, agar bo'lmasa default qiymat ishlatiladi
BOT_TOKEN = os.getenv("BOT_TOKEN", "8973459892:AAE0idRY0jRay53BJBKqXK4-gAAF7Jf4NVA")

# Asosiy admin Telegram ID (raqamli ID, @userinfobot orqali bilib olishingiz mumkin)
ADMIN_ID = int(os.getenv("ADMIN_ID", "6053396131"))

# Botga obuna talab qilinadigan kanal username (@ belgisisiz yoki bilan, ikkisi ham ishlaydi)
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "@nexoraguild")

# Admin bilan bog'lanish uchun username (FAQ va boshqa joylarda ko'rsatiladi)
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "@afruzelmurodov")

# ==========================================================
# AI YORDAMCHI (OpenAI GPT)
# ==========================================================

# OpenAI API key — https://platform.openai.com/api-keys dan oling
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "SIZNING_OPENAI_API_KEYINGIZ")

# Ishlatiladigan model (arzon va tez variant tavsiya etiladi)
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

# AI yordamchini yoqish/o'chirish (API key bo'lmasa False qiling)
AI_ASSISTANT_ENABLED = os.getenv("AI_ASSISTANT_ENABLED", "false").lower() == "true"
# ==========================================================
# TO'LOV TIZIMI (Payme / Click)
# ==========================================================

# Haqiqiy merchant integratsiyasi bo'lmaguncha, oddiy checkout havolalari ishlatiladi.
# Productionda bu yerga haqiqiy Payme/Click merchant API orqali generatsiya qilingan
# to'lov havolasi qo'yiladi.
PAYME_MERCHANT_ID = os.getenv("PAYME_MERCHANT_ID", "")
CLICK_MERCHANT_ID = os.getenv("CLICK_MERCHANT_ID", "")

PAYMENT_CARD_NUMBER = os.getenv("PAYMENT_CARD_NUMBER", "9860 0201 4177 9676")
PAYMENT_CARD_HOLDER = os.getenv("PAYMENT_CARD_HOLDER", "Elmurodov A.A")

# ==========================================================
# TILLAR
# ==========================================================

SUPPORTED_LANGUAGES = {
    "uz": "🇺🇿 O'zbekcha",
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
}
DEFAULT_LANGUAGE = "uz"

# ==========================================================
# DATABASE SOZLAMALARI
# ==========================================================

DB_NAME = os.getenv("DB_NAME", "nexora.db")

# ==========================================================
# QO'SHIMCHA SOZLAMALAR
# ==========================================================

# Bir sahifada nechta mutaxassis ko'rsatilsin (pagination)
SPECIALISTS_PER_PAGE = 5

# Buyurtmalarim bo'limida nechta oxirgi buyurtma ko'rsatilsin
ORDERS_HISTORY_LIMIT = 5

# Reyting so'rovi yuborilishidan oldin kutish vaqti (soniyalarda) — 24 soat
RATING_REQUEST_DELAY = 24 * 60 * 60  # 86400 soniya

# Kunlik statistika hisoboti yuboriladigan vaqt (soat:daqiqa, 24-soatlik format)
DAILY_REPORT_HOUR = 9
DAILY_REPORT_MINUTE = 0

# Xizmat turlari ro'yxati (buyurtma berishda tugmalar uchun)
SERVICE_TYPES = [
    "🤖 Telegram bot",
    "🌐 Web sayt",
    "📱 Mobil ilova",
    "🎨 Dizayn",
    "🧠 AI loyiha",
    "📈 SMM / Marketing",
    "🛒 Online do'kon",
    "🎬 Video montaj",
]

# Mutaxassislik yo'nalishlari ro'yxati (mutaxassis bo'lish so'rovnomasida)
SPECIALTY_TYPES = [
    "🐍 Python Developer",
    "🌐 Web Developer",
    "📱 Mobil Developer",
    "🎨 UI/UX Designer",
    "🧠 AI/ML mutaxassisi",
    "📈 SMM / Marketing",
    "🎬 Video montajchi",
    "✍️ Boshqa",
]

# FAQ matnlari (callback_data: faq_price, faq_time, faq_security, faq_quality, faq_support)
FAQ_ANSWERS = {
    "faq_price": (
        "💰 <b>NARXLAR QANDAY?</b>\n\n"
        "🤖 Telegram bot: $50 – $500\n"
        "🌐 Web sayt: $200 – $2000\n"
        "🎨 Dizayn: $30 – $300\n"
        "🧠 AI loyiha: $100 – $1000\n\n"
        "Narx loyihaning murakkabligiga qarab belgilanadi. "
        "Aniq narx olish uchun buyurtma bering — mutaxassis siz bilan bog'lanadi."
    ),
    "faq_time": (
        "⏱ <b>QANCHA VAQT KETADI?</b>\n\n"
        "🤖 Telegram bot: 3 – 7 kun\n"
        "🌐 Web sayt: 7 – 30 kun\n"
        "📱 Mobil ilova: 30 – 90 kun\n\n"
        "Muddat loyiha hajmiga va mutaxassisning bandligiga bog'liq."
    ),
    "faq_security": (
        "🔒 <b>XAVFSIZLIK</b>\n\n"
        "✅ Barcha mutaxassislar ro'yxatdan o'tgan va admin tomonidan tekshirilgan\n"
        "✅ To'lov faqat ish boshlanganidan keyin yoki kelishilgan bosqichlarda amalga oshiriladi\n"
        "✅ Har bir buyurtma tizimda qayd etiladi"
    ),
    "faq_quality": (
        "✅ <b>SIFAT KAFOLATI</b>\n\n"
        "🔄 7 kun ichida bepul o'zgartirishlar kiritiladi\n"
        "😊 Agar natija qoniqtirmasa, ish qayta bajariladi\n"
        "⭐ Har bir mutaxassis reyting tizimi orqali nazorat qilinadi"
    ),
    "faq_support": (
        "📞 <b>QO'LLAB-QUVVATLASH</b>\n\n"
        f"👤 Admin: {SUPPORT_USERNAME}\n"
        "🕘 Ish vaqti: 09:00 – 22:00\n"
        "⚡️ Javob berish vaqti: ~30 daqiqa"
    ),
}


# ==========================================================
# KO'P TILLI MATNLAR (i18n)
# ==========================================================
# Foydalanish: TEXTS[til]["kalit"]

TEXTS = {
    "uz": {
        "choose_language": "🌐 Tilni tanlang:",
        "language_set": "✅ Til o'zbekchaga o'zgartirildi.",
        "main_menu_title": "🏠 <b>Asosiy menyu</b>",
        "ai_thinking": "🤖 AI tahlil qilmoqda...",
        "ai_suggestion_title": "🤖 <b>AI TAVSIYASI</b>",
        "payment_title": "💳 <b>TO'LOV</b>",
        "chat_started": "💬 Chat boshlandi. Xabar yozing — u ikkinchi tomonga yetkaziladi.\nChatni tugatish uchun /endchat yozing.",
        "chat_ended": "❌ Chat tugatildi.",
        "chat_no_session": "Sizda hozir faol chat yo'q.",
        "search_prompt": "🔍 Qaysi xizmat yoki mutaxassislikni qidirmoqchisiz? (masalan: Python, Design)",
        "search_no_results": "😔 Hech narsa topilmadi. Boshqa kalit so'z bilan urinib ko'ring.",
    },
    "ru": {
        "choose_language": "🌐 Выберите язык:",
        "language_set": "✅ Язык изменён на русский.",
        "main_menu_title": "🏠 <b>Главное меню</b>",
        "ai_thinking": "🤖 AI анализирует...",
        "ai_suggestion_title": "🤖 <b>РЕКОМЕНДАЦИЯ AI</b>",
        "payment_title": "💳 <b>ОПЛАТА</b>",
        "chat_started": "💬 Чат начат. Напишите сообщение — оно будет передано собеседнику.\nЧтобы завершить чат, напишите /endchat.",
        "chat_ended": "❌ Чат завершён.",
        "chat_no_session": "У вас сейчас нет активного чата.",
        "search_prompt": "🔍 Какую услугу или специализацию вы ищете? (например: Python, Дизайн)",
        "search_no_results": "😔 Ничего не найдено. Попробуйте другое ключевое слово.",
    },
    "en": {
        "choose_language": "🌐 Choose your language:",
        "language_set": "✅ Language switched to English.",
        "main_menu_title": "🏠 <b>Main menu</b>",
        "ai_thinking": "🤖 AI is analyzing...",
        "ai_suggestion_title": "🤖 <b>AI SUGGESTION</b>",
        "payment_title": "💳 <b>PAYMENT</b>",
        "chat_started": "💬 Chat started. Send a message — it will be delivered to the other side.\nType /endchat to end the chat.",
        "chat_ended": "❌ Chat ended.",
        "chat_no_session": "You don't have an active chat right now.",
        "search_prompt": "🔍 Which service or specialty are you looking for? (e.g. Python, Design)",
        "search_no_results": "😔 Nothing found. Try a different keyword.",
    },
}


def t(lang: str, key: str) -> str:
    """Berilgan til va kalit bo'yicha matnni qaytaradi. Topilmasa o'zbek tilidan oladi."""
    return TEXTS.get(lang, TEXTS["uz"]).get(key, TEXTS["uz"].get(key, key))