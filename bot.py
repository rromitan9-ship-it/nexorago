"""
NEXORA GUILD — Telegram Bot
============================
Asosiy bot fayli. Aiogram 3.x asosida qurilgan.

Funksiyalar:
1. /start — chiroyli xush kelibsiz (tartib raqami, referral)
2. Asosiy menyu (2 ustunli inline keyboard)
3. Profil
4. Buyurtma berish (FSM)
5. Mutaxassis bo'lish (FSM)
6. Mutaxassislar katalogi (pagination)
7. Reyting tizimi (24 soatdan keyin avtomatik so'rov)
8. Referral tizimi
9. FAQ
10. Bildirishnomalar sozlamalari
11. Admin panel (statistika, broadcast, admin boshqaruvi)
12. Kunlik statistika (APScheduler orqali)
"""

import asyncio
import logging
import re

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode, ChatAction
from aiogram.filters import Command, CommandStart, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    FSInputFile, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import config
import database as db
import ai_helper

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)


# ==========================================================
# FSM HOLATLAR (STATES)
# ==========================================================

class OrderForm(StatesGroup):
    service = State()
    phone = State()
    description = State()


class SpecialistForm(StatesGroup):
    phone = State()
    specialty = State()
    experience = State()


class BroadcastForm(StatesGroup):
    waiting_text = State()


class RatingForm(StatesGroup):
    waiting_comment = State()


class ChannelPostForm(StatesGroup):
    waiting_text = State()


class SearchForm(StatesGroup):
    waiting_keyword = State()


# ==========================================================
# YORDAMCHI FUNKSIYALAR
# ==========================================================

PHONE_REGEX = re.compile(r"^\+998\d{9}$")


def normalize_phone(text: str) -> str | None:
    """Telefon raqamni +998XXXXXXXXX formatiga keltiradi. Noto'g'ri bo'lsa None qaytaradi."""
    cleaned = text.strip().replace(" ", "").replace("-", "")
    if cleaned.startswith("998") and len(cleaned) == 12:
        cleaned = "+" + cleaned
    elif cleaned.startswith("8") and len(cleaned) == 9:
        cleaned = "+998" + cleaned
    elif not cleaned.startswith("+"):
        cleaned = "+" + cleaned if cleaned.startswith("998") else cleaned

    if PHONE_REGEX.match(cleaned):
        return cleaned
    return None


async def is_subscribed(user_id: int) -> bool:
    """Foydalanuvchi kerakli kanalga obuna bo'lganini tekshiradi."""
    try:
        member = await bot.get_chat_member(chat_id=config.CHANNEL_USERNAME, user_id=user_id)
        return member.status not in ("left", "kicked")
    except Exception as e:
        logger.warning(f"Obuna tekshirishda xato: {e}")
        # Kanal topilmasa yoki xato bo'lsa, bloklamaymiz (UX buzilmasin)
        return True


def status_emoji(status: str) -> str:
    return {"pending": "⏳ Kutilmoqda", "accepted": "✅ Qabul qilindi", "rejected": "❌ Rad etildi"}.get(status, status)


def progress_bar(step: int, total: int) -> str:
    """Masalan: '🟢🟢⚪ 2/3 bosqich'"""
    filled = "🟢" * step + "⚪" * (total - step)
    return f"{filled} {step}/{total} bosqich"


# ==========================================================
# KLAVIATURALAR (KEYBOARDS)
# ==========================================================

def kb_subscribe_check() -> InlineKeyboardMarkup:
    channel = config.CHANNEL_USERNAME.lstrip("@")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Kanalga obuna bo'lish", url=f"https://t.me/{channel}")],
        [InlineKeyboardButton(text="✅ Tekshirish", callback_data="check_sub")]
    ])


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Buyurtma berish", callback_data="order"),
         InlineKeyboardButton(text="👨‍💻 Mutaxassis bo'lish", callback_data="specialist")],
        [InlineKeyboardButton(text="📂 Loyihalarimiz", callback_data="portfolio"),
         InlineKeyboardButton(text="⭐ Mutaxassislar", callback_data="specialists_list")],
        [InlineKeyboardButton(text="👤 Mening profilim", callback_data="profile"),
         InlineKeyboardButton(text="📦 Buyurtmalarim", callback_data="my_orders")],
        [InlineKeyboardButton(text="❓ FAQ", callback_data="faq"),
         InlineKeyboardButton(text="🔔 Bildirishnomalar", callback_data="notifications")],
        [InlineKeyboardButton(text="🎁 Referral", callback_data="referral"),
         InlineKeyboardButton(text="🌟 Biz haqimizda", callback_data="about")],
        [InlineKeyboardButton(text="🔍 Qidiruv", callback_data="search"),
         InlineKeyboardButton(text="🌐 Til", callback_data="change_language")],
        [InlineKeyboardButton(text="💬 Admin", callback_data="admin")],
    ])


def kb_language_select(prefix: str = "lang") -> InlineKeyboardMarkup:
    """Til tanlash klaviaturasi. prefix orqali turli kontekstlarda ishlatish mumkin
    (masalan birinchi /start uchun 'lang_init', keyinroq o'zgartirish uchun 'lang')."""
    buttons = [
        [InlineKeyboardButton(text=label, callback_data=f"{prefix}_{code}")]
        for code, label in config.SUPPORTED_LANGUAGES.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)



def kb_back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
    ])


def kb_cancel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_fsm")]
    ])


def kb_services() -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for i, service in enumerate(config.SERVICE_TYPES, 1):
        row.append(InlineKeyboardButton(text=service, callback_data=f"svc_{i}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_fsm")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_specialties() -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for i, spec in enumerate(config.SPECIALTY_TYPES, 1):
        row.append(InlineKeyboardButton(text=spec, callback_data=f"spcty_{i}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_fsm")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def kb_admin_order_actions(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Qabul qilish", callback_data=f"order_accept_{order_id}"),
         InlineKeyboardButton(text="❌ Rad etish", callback_data=f"order_reject_{order_id}")]
    ])


def kb_admin_specialist_actions(spec_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"spec_accept_{spec_id}"),
         InlineKeyboardButton(text="❌ Rad etish", callback_data=f"spec_reject_{spec_id}")]
    ])


def kb_rating(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐1", callback_data=f"rate_{order_id}_1"),
         InlineKeyboardButton(text="⭐⭐2", callback_data=f"rate_{order_id}_2"),
         InlineKeyboardButton(text="⭐⭐⭐3", callback_data=f"rate_{order_id}_3")],
        [InlineKeyboardButton(text="⭐⭐⭐⭐4", callback_data=f"rate_{order_id}_4"),
         InlineKeyboardButton(text="⭐⭐⭐⭐⭐5", callback_data=f"rate_{order_id}_5")]
    ])


def kb_payment_options(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Payme orqali to'lash", callback_data=f"pay_payme_{order_id}")],
        [InlineKeyboardButton(text="💳 Click orqali to'lash", callback_data=f"pay_click_{order_id}")],
        [InlineKeyboardButton(text="💳 Karta orqali (qo'lda)", callback_data=f"pay_card_{order_id}")],
        [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
    ])


def kb_start_chat(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💬 Mutaxassis bilan chat", callback_data=f"chat_start_{order_id}")]
    ])


def kb_specialists_page(page: int, total: int, per_page: int) -> InlineKeyboardMarkup:
    total_pages = max(1, (total + per_page - 1) // per_page)
    nav_row = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"specpage_{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav_row.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"specpage_{page + 1}"))
    return InlineKeyboardMarkup(inline_keyboard=[
        nav_row,
        [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
    ])


def kb_faq_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💰 Narxlar qanday?", callback_data="faq_price")],
        [InlineKeyboardButton(text="⏱ Qancha vaqt ketadi?", callback_data="faq_time")],
        [InlineKeyboardButton(text="🔒 Xavfsizlik", callback_data="faq_security")],
        [InlineKeyboardButton(text="✅ Sifat kafolati", callback_data="faq_quality")],
        [InlineKeyboardButton(text="📞 Qo'llab-quvvatlash", callback_data="faq_support")],
        [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
    ])


def kb_faq_back() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ FAQ ga qaytish", callback_data="faq")]
    ])


def kb_notifications(settings: dict) -> InlineKeyboardMarkup:
    def mark(field):
        return "✅" if settings.get(field) == 1 else "❌"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{mark('new_specialists')} Yangi mutaxassislar",
                               callback_data="notif_toggle_new_specialists")],
        [InlineKeyboardButton(text=f"{mark('promotions')} Aksiyalar va chegirmalar",
                               callback_data="notif_toggle_promotions")],
        [InlineKeyboardButton(text=f"{mark('order_updates')} Buyurtma yangilanishi",
                               callback_data="notif_toggle_order_updates")],
        [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
    ])


def kb_admin_panel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Statistika", callback_data="admin_stats")],
        [InlineKeyboardButton(text="📦 Oxirgi buyurtmalar", callback_data="admin_orders")],
        [InlineKeyboardButton(text="📣 Broadcast", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
    ])


# ==========================================================
# 1. /start — CHIROYLI XUSH KELIBSIZ
# ==========================================================

@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await asyncio.sleep(1)

    user_id = message.from_user.id
    fullname = message.from_user.full_name
    username = message.from_user.username or "yo'q"

    existing_user = db.get_user(user_id)

    # Referral kodini argumentdan o'qish (/start REF123456)
    referred_by = None
    if command.args and command.args.startswith("REF"):
        ref_code = command.args
        ref_user = _find_user_by_ref_code(ref_code)
        if ref_user and ref_user["tg_id"] != user_id:
            referred_by = ref_user["tg_id"]

    if existing_user is None:
        # Yangi foydalanuvchi — avval til tanlashni so'raymiz, keyin davom etamiz
        await state.update_data(pending_referred_by=referred_by)
        await message.answer(
            "👋 Salom! / Привет! / Hello!\n\n" + config.t("uz", "choose_language"),
            reply_markup=kb_language_select(prefix="lang_init")
        )
        return

    # Mavjud foydalanuvchi — to'g'ridan-to'g'ri davom etamiz
    await _continue_start_flow(message, user_id, fullname, username, referred_by=None, is_new_override=False)


@router.callback_query(F.data.startswith("lang_init_"))
async def cb_language_init(callback: CallbackQuery, state: FSMContext):
    """Yangi foydalanuvchi birinchi marta til tanlaganda chaqiriladi."""
    lang_code = callback.data.replace("lang_init_", "")
    if lang_code not in config.SUPPORTED_LANGUAGES:
        await callback.answer()
        return

    data = await state.get_data()
    referred_by = data.get("pending_referred_by")
    await state.clear()

    user = callback.from_user
    is_new, order_number = db.add_user(
        user.id, user.full_name, user.username or "yo'q",
        referred_by=referred_by, language=lang_code
    )

    if referred_by:
        try:
            await bot.send_message(
                referred_by,
                "🎉 Tabriklaymiz! Sizning referral havolangiz orqali yangi a'zo qo'shildi.\n"
                "🎁 Sizga 1 oy Premium taqdim etildi!"
            )
        except Exception as e:
            logger.warning(f"Referral xabarini yuborishda xato: {e}")

    await callback.message.delete()
    await _continue_start_flow(
        callback.message, user.id, user.full_name, user.username or "yo'q",
        referred_by=referred_by, is_new_override=is_new, order_number_override=order_number
    )
    await callback.answer()


async def _continue_start_flow(message: Message, user_id: int, fullname: str, username: str,
                                 referred_by=None, is_new_override=None, order_number_override=None):
    """Til tanlangandan keyin (yoki mavjud foydalanuvchi uchun) obuna tekshirib,
    xush kelibsiz xabarini yuboradi."""

    if is_new_override is None:
        # Mavjud foydalanuvchi yo'li uchun qiymatlar kerak emas
        is_new, order_number = False, None
    else:
        is_new, order_number = is_new_override, order_number_override

    # Obuna tekshiruvi
    subscribed = await is_subscribed(user_id)
    if not subscribed:
        await message.answer(
            f"👋 Salom, {fullname}!\n\n"
            f"Botdan to'liq foydalanish uchun avval kanalimizga obuna bo'ling:",
            reply_markup=kb_subscribe_check()
        )
        return

    if is_new:
        text = f"🎉 Xush kelibsiz, <b>{fullname}</b>!\n\nSiz <b>#{order_number}</b>-a'zosiz!"
        if referred_by:
            text += "\n\n🎁 Siz referral havola orqali keldingiz — birinchi buyurtmangizda <b>5% chegirma</b> sizni kutmoqda!"
    else:
        text = f"😊 Qaytib keldingiz, <b>{fullname}</b>! Sog'indik!"

    try:
        photo = FSInputFile("logo.jpg")
        await message.answer_photo(photo=photo, caption=text, reply_markup=main_menu())
    except Exception:
        # logo.jpg topilmasa, faqat matn yuboriladi
        await message.answer(text, reply_markup=main_menu())


@router.callback_query(F.data.startswith("lang_") & ~F.data.startswith("lang_init_"))
async def cb_change_language(callback: CallbackQuery):
    """Asosiy menyudagi '🌐 Til' tugmasi orqali tilni keyinroq o'zgartirish."""
    lang_code = callback.data.replace("lang_", "")
    if lang_code not in config.SUPPORTED_LANGUAGES:
        await callback.answer()
        return
    db.set_user_language(callback.from_user.id, lang_code)
    await callback.message.edit_text(
        config.t(lang_code, "language_set"),
        reply_markup=kb_back_to_menu()
    )
    await callback.answer()


@router.callback_query(F.data == "change_language")
async def cb_change_language_entry(callback: CallbackQuery):
    await callback.message.edit_text(
        config.t(db.get_user_language(callback.from_user.id), "choose_language"),
        reply_markup=kb_language_select(prefix="lang")
    )
    await callback.answer()


def _find_user_by_ref_code(ref_code: str) -> dict | None:
    """Referral kod orqali foydalanuvchini topish."""
    conn = db.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE referral_code = ?", (ref_code,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


@router.callback_query(F.data == "check_sub")
async def cb_check_sub(callback: CallbackQuery, state: FSMContext):
    subscribed = await is_subscribed(callback.from_user.id)
    if subscribed:
        await callback.message.delete()
        await _send_welcome_after_sub(callback.message, callback.from_user)
    else:
        await callback.answer("❌ Siz hali kanalga obuna bo'lmadingiz!", show_alert=True)


async def _send_welcome_after_sub(message: Message, user):
    """Obunadan keyin xush kelibsiz xabarini yuborish."""
    existing = db.get_user(user.id)
    is_new, order_number = (False, None) if existing else db.add_user(user.id, user.full_name, user.username or "yo'q")
    text = (
        f"🎉 Xush kelibsiz, <b>{user.full_name}</b>!\n\nSiz <b>#{order_number}</b>-a'zosiz!"
        if is_new else
        f"😊 Qaytib keldingiz, <b>{user.full_name}</b>! Sog'indik!"
    )
    try:
        photo = FSInputFile("logo.jpg")
        await message.answer_photo(photo=photo, caption=text, reply_markup=main_menu())
    except Exception:
        await message.answer(text, reply_markup=main_menu())


@router.callback_query(F.data == "back_to_menu")
async def cb_back_to_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    try:
        await callback.message.edit_text("🏠 <b>Asosiy menyu</b>", reply_markup=main_menu())
    except Exception:
        await callback.message.answer("🏠 <b>Asosiy menyu</b>", reply_markup=main_menu())
    await callback.answer()


@router.callback_query(F.data == "cancel_fsm")
async def cb_cancel_fsm(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Jarayon bekor qilindi.", reply_markup=kb_back_to_menu())
    await callback.answer()


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ Joriy jarayon bekor qilindi.", reply_markup=kb_back_to_menu())


@router.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery):
    await callback.answer()


# ==========================================================
# 2. PROFIL
# ==========================================================

@router.callback_query(F.data == "profile")
async def cb_profile(callback: CallbackQuery):
    user_id = callback.from_user.id
    user = db.get_user(user_id)
    if not user:
        await callback.answer("Iltimos, /start bosing.", show_alert=True)
        return

    orders = db.get_user_orders(user_id, limit=1000)
    total_orders = len(orders)
    last_status = status_emoji(orders[0]["status"]) if orders else "Hali yo'q"

    specialist = db.get_specialist_by_tg_id(user_id)
    spec_status = status_emoji(specialist["status"]) if specialist else "Ariza topshirilmagan"

    created_date = user["created_at"][:10] if user.get("created_at") else "—"

    text = (
        "👤 <b>MENING PROFILIM</b>\n\n"
        f"📛 Ism: {user['fullname']}\n"
        f"👤 Username: @{user['username']}\n"
        f"📅 Qo'shilgan: {created_date}\n\n"
        f"📦 Jami buyurtmalar: {total_orders} ta\n"
        f"🔄 Oxirgi buyurtma: {last_status}\n\n"
        f"👨‍💻 Mutaxassis: {spec_status}\n\n"
        f"🎁 Referral kod: {user['referral_code']}\n"
        f"👥 Taklif qilganlar: {user['referral_count']} kishi"
    )
    await callback.message.edit_text(text, reply_markup=kb_back_to_menu())
    await callback.answer()


# ==========================================================
# 4. BUYURTMALARIM
# ==========================================================

@router.callback_query(F.data == "my_orders")
async def cb_my_orders(callback: CallbackQuery):
    user_id = callback.from_user.id
    orders = db.get_user_orders(user_id, limit=config.ORDERS_HISTORY_LIMIT)

    if not orders:
        await callback.message.edit_text(
            "📦 <b>Buyurtmalarim</b>\n\nHali buyurtma bermadingiz.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🚀 Buyurtma berish", callback_data="order")],
                [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
            ])
        )
        await callback.answer()
        return

    lines = ["📦 <b>BUYURTMALARIM</b>\n"]
    for o in orders:
        date = o["created_at"][:10] if o.get("created_at") else "—"
        lines.append(
            f"🔹 №{o['id']} — {o['service']}\n"
            f"   📅 {date}  |  {status_emoji(o['status'])}\n"
        )
    await callback.message.edit_text("\n".join(lines), reply_markup=kb_back_to_menu())
    await callback.answer()


# ==========================================================
# 3. BUYURTMA BERISH (FSM)
# ==========================================================

@router.callback_query(F.data == "order")
async def cb_order_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(OrderForm.service)
    await callback.message.edit_text(
        f"🚀 <b>BUYURTMA BERISH</b>\n{progress_bar(1, 3)}\n\nXizmat turini tanlang:",
        reply_markup=kb_services()
    )
    await callback.answer()


@router.callback_query(StateFilter(OrderForm.service), F.data.startswith("svc_"))
async def cb_order_service_chosen(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split("_")[1]) - 1
    if idx < 0 or idx >= len(config.SERVICE_TYPES):
        await callback.answer("Noto'g'ri tanlov.", show_alert=True)
        return
    service = config.SERVICE_TYPES[idx]
    await state.update_data(service=service)
    await state.set_state(OrderForm.phone)
    await callback.message.edit_text(
        f"✅ Xizmat: <b>{service}</b>\n{progress_bar(2, 3)}\n\n📞 Telefon raqamingizni kiriting (+998XXXXXXXXX):",
        reply_markup=kb_cancel()
    )
    await callback.answer()


@router.message(StateFilter(OrderForm.phone))
async def msg_order_phone(message: Message, state: FSMContext):
    phone = normalize_phone(message.text)
    if not phone:
        await message.answer(
            "❌ Telefon raqam noto'g'ri formatda.\nIltimos, +998XXXXXXXXX ko'rinishida kiriting:",
            reply_markup=kb_cancel()
        )
        return
    await state.update_data(phone=phone)
    await state.set_state(OrderForm.description)
    await message.answer(
        f"{progress_bar(3, 3)}\n\n📝 Endi loyihangiz haqida batafsil yozing (nima qilishni xohlaysiz, qancha vaqtda kerak va h.k.):",
        reply_markup=kb_cancel()
    )


@router.message(StateFilter(OrderForm.description))
async def msg_order_description(message: Message, state: FSMContext):
    data = await state.get_data()
    service = data["service"]
    phone = data["phone"]
    description = message.text

    order_id = db.add_order(message.from_user.id, service, phone, description)
    await state.clear()

    await message.answer(
        f"✅ <b>Buyurtmangiz qabul qilindi!</b>\n\n"
        f"🔹 Buyurtma raqami: #{order_id}\n"
        f"🔹 Xizmat: {service}\n\n"
        f"Tez orada admin tomonidan ko'rib chiqiladi va siz bilan bog'lanamiz.",
        reply_markup=kb_back_to_menu()
    )

    # Adminga xabar
    admin_text = (
        f"🆕 <b>YANGI BUYURTMA #{order_id}</b>\n\n"
        f"👤 Mijoz: {message.from_user.full_name} (@{message.from_user.username or 'yo_q'})\n"
        f"🆔 ID: {message.from_user.id}\n"
        f"🔹 Xizmat: {service}\n"
        f"📞 Tel: {phone}\n"
        f"📝 Tavsif: {description}"
    )
    await _notify_admins(admin_text, reply_markup=kb_admin_order_actions(order_id))

    # AI tavsiya — fonda ishlaydi, mijozni va keyin adminni AI tahlili bilan tanishtiradi
    asyncio.create_task(_run_ai_suggestion(order_id, message.from_user.id, service, description))


async def _run_ai_suggestion(order_id: int, client_id: int, service: str, description: str):
    """OpenAI orqali buyurtmani tahlil qilib, mijozga va adminlarga tavsiya yuboradi."""
    thinking_msg = None
    try:
        lang = db.get_user_language(client_id)
        thinking_msg = await bot.send_message(client_id, config.t(lang, "ai_thinking"))
    except Exception:
        pass

    suggestion = await ai_helper.get_order_suggestion(service, description)

    if thinking_msg:
        try:
            await thinking_msg.delete()
        except Exception:
            pass

    if not suggestion:
        return  # AI o'chirilgan yoki xato bo'lsa, jim o'tib ketamiz

    db.save_ai_suggestion(order_id, suggestion["summary"], suggestion["price_range"])

    lang = db.get_user_language(client_id)
    client_text = ai_helper.format_suggestion_text(suggestion, config.t(lang, "ai_suggestion_title"))
    try:
        await bot.send_message(client_id, client_text)
    except Exception as e:
        logger.warning(f"AI tavsiyasini mijozga yuborishda xato: {e}")

    admin_text = f"🤖 <b>Buyurtma #{order_id} uchun AI tahlili:</b>\n\n" + ai_helper.format_suggestion_text(
        suggestion, "🤖 AI TAVSIYASI"
    )
    await _notify_admins(admin_text)


async def _notify_admins(text: str, reply_markup=None):
    """Barcha adminlarga xabar yuboradi."""
    admins = db.get_all_admins()
    admin_ids = {a["tg_id"] for a in admins}
    admin_ids.add(config.ADMIN_ID)
    for admin_id in admin_ids:
        try:
            await bot.send_message(admin_id, text, reply_markup=reply_markup)
        except Exception as e:
            logger.warning(f"Admin {admin_id} ga xabar yuborilmadi: {e}")


# ==========================================================
# TO'LOV TIZIMI (Payme / Click / Karta)
# ==========================================================

@router.callback_query(F.data.startswith("pay_payme_"))
async def cb_pay_payme(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[-1])
    order = db.get_order(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    payment_id = db.add_payment(order_id, callback.from_user.id, "kelishilgan narx", "payme")

    if config.PAYME_MERCHANT_ID:
        pay_url = f"https://checkout.paycom.uz/{config.PAYME_MERCHANT_ID}?order_id={order_id}"
        text = (
            f"💳 <b>PAYME ORQALI TO'LOV</b>\n\n"
            f"Buyurtma: #{order_id}\n\n"
            f"To'lash uchun havolani bosing:\n👉 {pay_url}"
        )
    else:
        text = (
            f"💳 <b>PAYME ORQALI TO'LOV</b>\n\n"
            f"Buyurtma: #{order_id}\n\n"
            f"⚠️ Payme integratsiyasi hozircha sozlanmoqda.\n"
            f"Iltimos, to'lov uchun admin bilan bog'laning: {config.SUPPORT_USERNAME}"
        )

    await callback.message.edit_text(text, reply_markup=kb_back_to_menu())
    await callback.answer()
    await _notify_admins(f"💳 Mijoz #{order_id} buyurtma uchun Payme to'lovini boshladi (payment_id={payment_id}).")


@router.callback_query(F.data.startswith("pay_click_"))
async def cb_pay_click(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[-1])
    order = db.get_order(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    payment_id = db.add_payment(order_id, callback.from_user.id, "kelishilgan narx", "click")

    if config.CLICK_MERCHANT_ID:
        pay_url = f"https://my.click.uz/services/pay?merchant_id={config.CLICK_MERCHANT_ID}&order_id={order_id}"
        text = (
            f"💳 <b>CLICK ORQALI TO'LOV</b>\n\n"
            f"Buyurtma: #{order_id}\n\n"
            f"To'lash uchun havolani bosing:\n👉 {pay_url}"
        )
    else:
        text = (
            f"💳 <b>CLICK ORQALI TO'LOV</b>\n\n"
            f"Buyurtma: #{order_id}\n\n"
            f"⚠️ Click integratsiyasi hozircha sozlanmoqda.\n"
            f"Iltimos, to'lov uchun admin bilan bog'laning: {config.SUPPORT_USERNAME}"
        )

    await callback.message.edit_text(text, reply_markup=kb_back_to_menu())
    await callback.answer()
    await _notify_admins(f"💳 Mijoz #{order_id} buyurtma uchun Click to'lovini boshladi (payment_id={payment_id}).")


@router.callback_query(F.data.startswith("pay_card_"))
async def cb_pay_card(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[-1])
    order = db.get_order(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    db.add_payment(order_id, callback.from_user.id, "kelishilgan narx", "card")

    text = (
        f"💳 <b>KARTA ORQALI TO'LOV</b>\n\n"
        f"Buyurtma: #{order_id}\n\n"
        f"💳 Karta raqami: <code>{config.PAYMENT_CARD_NUMBER}</code>\n"
        f"👤 Karta egasi: {config.PAYMENT_CARD_HOLDER}\n\n"
        f"To'lovni amalga oshirgandan so'ng, screenshot (chek) bilan admin'ga yuboring: {config.SUPPORT_USERNAME}"
    )
    await callback.message.edit_text(text, reply_markup=kb_back_to_menu())
    await callback.answer()


@router.callback_query(F.data.startswith("order_accept_"))
async def cb_order_accept(callback: CallbackQuery):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Sizda ruxsat yo'q.", show_alert=True)
        return
    order_id = int(callback.data.split("_")[-1])
    order = db.get_order(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    db.update_order_status(order_id, "accepted")
    await callback.message.edit_text(callback.message.text + "\n\n✅ <b>QABUL QILINDI</b>")
    await callback.answer("Qabul qilindi ✅")

    try:
        await bot.send_message(
            order["client_id"],
            f"🎉 Buyurtmangiz #{order_id} qabul qilindi!\nTez orada siz bilan bog'lanishadi.\n\n"
            f"To'lovni amalga oshirish va mutaxassis bilan bog'lanish uchun quyidagi tugmalardan foydalaning:",
        )
        await bot.send_message(
            order["client_id"],
            "💳 To'lov usulini tanlang:",
            reply_markup=kb_payment_options(order_id)
        )
        await bot.send_message(
            order["client_id"],
            "💬 Mutaxassis bilan to'g'ridan-to'g'ri (anonim) bog'lanish:",
            reply_markup=kb_start_chat(order_id)
        )
    except Exception as e:
        logger.warning(f"Mijozga xabar yuborilmadi: {e}")


@router.callback_query(F.data.startswith("order_reject_"))
async def cb_order_reject(callback: CallbackQuery):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Sizda ruxsat yo'q.", show_alert=True)
        return
    order_id = int(callback.data.split("_")[-1])
    order = db.get_order(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    db.update_order_status(order_id, "rejected")
    await callback.message.edit_text(callback.message.text + "\n\n❌ <b>RAD ETILDI</b>")
    await callback.answer("Rad etildi ❌")

    try:
        await bot.send_message(
            order["client_id"],
            f"😔 Buyurtmangiz #{order_id} afsuski rad etildi.\nBatafsil ma'lumot uchun admin bilan bog'laning: {config.SUPPORT_USERNAME}"
        )
    except Exception as e:
        logger.warning(f"Mijozga xabar yuborilmadi: {e}")


# ==========================================================
# 4. MUTAXASSIS BO'LISH (FSM)
# ==========================================================

@router.callback_query(F.data == "specialist")
async def cb_specialist_start(callback: CallbackQuery, state: FSMContext):
    existing = db.get_specialist_by_tg_id(callback.from_user.id)
    if existing:
        await callback.message.edit_text(
            f"⚠️ Siz allaqachon ariza topshirgansiz.\n\nHolat: {status_emoji(existing['status'])}",
            reply_markup=kb_back_to_menu()
        )
        await callback.answer()
        return

    await state.set_state(SpecialistForm.phone)
    await callback.message.edit_text(
        "👨‍💻 <b>MUTAXASSIS BO'LISH</b>\n\n📞 Telefon raqamingizni kiriting (+998XXXXXXXXX):",
        reply_markup=kb_cancel()
    )
    await callback.answer()


@router.message(StateFilter(SpecialistForm.phone))
async def msg_specialist_phone(message: Message, state: FSMContext):
    phone = normalize_phone(message.text)
    if not phone:
        await message.answer(
            "❌ Telefon raqam noto'g'ri formatda.\nIltimos, +998XXXXXXXXX ko'rinishida kiriting:",
            reply_markup=kb_cancel()
        )
        return
    await state.update_data(phone=phone)
    await state.set_state(SpecialistForm.specialty)
    await message.answer("💼 Yo'nalishingizni tanlang:", reply_markup=kb_specialties())


@router.callback_query(StateFilter(SpecialistForm.specialty), F.data.startswith("spcty_"))
async def cb_specialist_specialty_chosen(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.split("_")[1]) - 1
    if idx < 0 or idx >= len(config.SPECIALTY_TYPES):
        await callback.answer("Noto'g'ri tanlov.", show_alert=True)
        return
    specialty = config.SPECIALTY_TYPES[idx]
    await state.update_data(specialty=specialty)
    await state.set_state(SpecialistForm.experience)
    await callback.message.edit_text(
        f"✅ Yo'nalish: <b>{specialty}</b>\n\n"
        f"📝 Tajribangiz va portfolio haqida yozing (necha yil ishlagansiz, qaysi loyihalar qilgansiz va h.k.):",
        reply_markup=kb_cancel()
    )
    await callback.answer()


@router.message(StateFilter(SpecialistForm.experience))
async def msg_specialist_experience(message: Message, state: FSMContext):
    data = await state.get_data()
    phone = data["phone"]
    specialty = data["specialty"]
    experience = message.text

    success, result = db.add_specialist_application(
        message.from_user.id, message.from_user.full_name, phone, specialty, experience
    )
    await state.clear()

    if not success:
        await message.answer(
            f"⚠️ Siz allaqachon ariza topshirgansiz. Holat: {status_emoji(result)}",
            reply_markup=kb_back_to_menu()
        )
        return

    spec_id = result
    await message.answer(
        "✅ <b>Arizangiz qabul qilindi!</b>\n\nAdmin tomonidan ko'rib chiqilgandan so'ng sizga xabar beramiz.",
        reply_markup=kb_back_to_menu()
    )

    admin_text = (
        f"🆕 <b>YANGI MUTAXASSIS ARIZASI #{spec_id}</b>\n\n"
        f"👤 Ism: {message.from_user.full_name} (@{message.from_user.username or 'yo_q'})\n"
        f"🆔 ID: {message.from_user.id}\n"
        f"💼 Yo'nalish: {specialty}\n"
        f"📞 Tel: {phone}\n"
        f"📝 Tajriba: {experience}"
    )
    await _notify_admins(admin_text, reply_markup=kb_admin_specialist_actions(spec_id))


@router.callback_query(F.data.startswith("spec_accept_"))
async def cb_specialist_accept(callback: CallbackQuery):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Sizda ruxsat yo'q.", show_alert=True)
        return
    spec_id = int(callback.data.split("_")[-1])
    specialist = db.get_specialist_by_id(spec_id)
    if not specialist:
        await callback.answer("Topilmadi.", show_alert=True)
        return

    db.update_specialist_status(spec_id, "accepted")
    await callback.message.edit_text(callback.message.text + "\n\n✅ <b>TASDIQLANDI</b>")
    await callback.answer("Tasdiqlandi ✅")

    try:
        await bot.send_message(
            specialist["tg_id"],
            "🎉 Tabriklaymiz! Siz Nexora Guild mutaxassisi sifatida tasdiqlandingiz!"
        )
    except Exception as e:
        logger.warning(f"Xabar yuborilmadi: {e}")

    # Bildirishnoma yoqilgan foydalanuvchilarga yangi mutaxassis haqida xabar
    notif_ids = db.get_all_user_ids(only_notif_field="new_specialists")
    for uid in notif_ids:
        try:
            await bot.send_message(
                uid,
                f"🆕 Yangi mutaxassis qo'shildi: {specialist['specialty']}!\n⭐ Mutaxassislar bo'limidan ko'rishingiz mumkin."
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("spec_reject_"))
async def cb_specialist_reject(callback: CallbackQuery):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Sizda ruxsat yo'q.", show_alert=True)
        return
    spec_id = int(callback.data.split("_")[-1])
    specialist = db.get_specialist_by_id(spec_id)
    if not specialist:
        await callback.answer("Topilmadi.", show_alert=True)
        return

    db.update_specialist_status(spec_id, "rejected")
    await callback.message.edit_text(callback.message.text + "\n\n❌ <b>RAD ETILDI</b>")
    await callback.answer("Rad etildi ❌")

    try:
        await bot.send_message(
            specialist["tg_id"],
            f"😔 Afsuski, arizangiz rad etildi.\nBatafsil: {config.SUPPORT_USERNAME}"
        )
    except Exception as e:
        logger.warning(f"Xabar yuborilmadi: {e}")


# ==========================================================
# 5. MUTAXASSISLAR KATALOGI (pagination)
# ==========================================================

async def _render_specialists_page(page: int) -> tuple[str, InlineKeyboardMarkup]:
    specialists, total = db.get_specialists_page(page=page, per_page=config.SPECIALISTS_PER_PAGE)
    total_pages = max(1, (total + config.SPECIALISTS_PER_PAGE - 1) // config.SPECIALISTS_PER_PAGE)

    if not specialists:
        text = "👨‍💻 <b>NEXORA MUTAXASSISLARI</b>\n\nHozircha tasdiqlangan mutaxassislar yo'q."
    else:
        lines = [f"👨‍💻 <b>NEXORA MUTAXASSISLARI</b>\nSahifa {page + 1}/{total_pages}\n"]
        start_num = page * config.SPECIALISTS_PER_PAGE + 1
        for i, s in enumerate(specialists, start=start_num):
            rating = round(s["avg_rating"], 1) if s["avg_rating"] else 0
            lines.append(
                f"{i}. 👤 {s['fullname']}\n"
                f"   💼 {s['specialty']}\n"
                f"   ⭐ {rating}/5.0  |  {s['review_count']} ta sharh\n"
            )
        text = "\n".join(lines)

    kb = kb_specialists_page(page, total, config.SPECIALISTS_PER_PAGE)
    return text, kb


@router.callback_query(F.data == "specialists_list")
async def cb_specialists_list(callback: CallbackQuery):
    text, kb = await _render_specialists_page(0)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("specpage_"))
async def cb_specialists_page_nav(callback: CallbackQuery):
    page = int(callback.data.split("_")[1])
    text, kb = await _render_specialists_page(page)
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


# ==========================================================
# 6. REYTING TIZIMI
# ==========================================================
# Eslatma: reyting so'rovi background task orqali (24 soatdan keyin)
# yoki APScheduler orqali avtomatik yuboriladi (pastda check_pending_ratings funksiyasi).

@router.callback_query(F.data.startswith("rate_"))
async def cb_rate_order(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    order_id = int(parts[1])
    rating = int(parts[2])

    order = db.get_order(order_id)
    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return
    if order["client_id"] != callback.from_user.id:
        await callback.answer("⛔ Bu sizning buyurtmangiz emas.", show_alert=True)
        return

    specialist_tg_id = order.get("assigned_specialist")
    added = db.add_review(order_id, callback.from_user.id, specialist_tg_id, rating)

    if not added:
        await callback.message.edit_text("⚠️ Siz bu buyurtmaga allaqachon baho bergansiz.")
        await callback.answer()
        return

    await state.update_data(rating_order_id=order_id)
    await state.set_state(RatingForm.waiting_comment)

    stars = "⭐" * rating
    await callback.message.edit_text(
        f"Rahmat! Siz {stars} baho berdingiz.\n\n"
        f"Agar xohlasangiz, qisqacha izoh qoldiring (yoki /cancel yozing o'tkazib yuborish uchun):"
    )
    await callback.answer()


@router.message(StateFilter(RatingForm.waiting_comment))
async def msg_rating_comment(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data.get("rating_order_id")

    conn = db.get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE reviews SET comment = ? WHERE order_id = ?", (message.text, order_id))
    conn.commit()
    conn.close()

    await state.clear()
    await message.answer("✅ Izohingiz uchun rahmat! Fikringiz biz uchun muhim.", reply_markup=kb_back_to_menu())


async def check_pending_ratings():
    """APScheduler tomonidan muntazam chaqiriladi: 24 soat o'tgan accepted
    buyurtmalar uchun mijozga reyting so'rovi yuboradi."""
    pending = db.get_orders_pending_rating()
    for order in pending:
        try:
            await bot.send_message(
                order["client_id"],
                f"⭐ Buyurtmangiz #{order['id']} ({order['service']}) bo'yicha xizmatni qanday baholaysiz?",
                reply_markup=kb_rating(order["id"])
            )
            db.mark_rating_requested(order["id"])
        except Exception as e:
            logger.warning(f"Reyting so'rovi yuborilmadi (order {order['id']}): {e}")


# ==========================================================
# 7. REFERRAL TIZIMI
# ==========================================================

async def _build_referral_text(user_id: int) -> str | None:
    """Referral matnini tayyorlaydi. Foydalanuvchi topilmasa None qaytaradi."""
    user = db.get_user(user_id)
    if not user:
        return None

    bot_username = (await bot.get_me()).username
    link = f"https://t.me/{bot_username}?start={user['referral_code']}"

    return (
        "🎁 <b>REFERRAL DASTURI</b>\n\n"
        f"Sizning havolangiz:\n👉 {link}\n\n"
        "Mukofotlar:\n"
        "✅ Har bir taklif → 1 oy Premium\n"
        "✅ Do'stingiz → 5% chegirma\n\n"
        f"📊 Taklif qilganlaringiz: {user['referral_count']} kishi\n"
        f"🎁 Mukofotlaringiz: {user['referral_count']} oy Premium"
    )


@router.message(Command("referral"))
async def cmd_referral(message: Message):
    text = await _build_referral_text(message.from_user.id)
    if text is None:
        await message.answer("Iltimos, avval /start bosing.")
        return
    await message.answer(text)


@router.callback_query(F.data == "referral")
async def cb_referral(callback: CallbackQuery):
    text = await _build_referral_text(callback.from_user.id)
    if text is None:
        await callback.answer("Iltimos, avval /start bosing.", show_alert=True)
        return
    await callback.message.edit_text(text, reply_markup=kb_back_to_menu())
    await callback.answer()


# ==========================================================
# 8. FAQ BO'LIMI
# ==========================================================

@router.callback_query(F.data == "faq")
async def cb_faq(callback: CallbackQuery):
    await callback.message.edit_text("❓ <b>FAQ — TEZ-TEZ SO'RALADIGAN SAVOLLAR</b>", reply_markup=kb_faq_menu())
    await callback.answer()


@router.callback_query(F.data.startswith("faq_"))
async def cb_faq_answer(callback: CallbackQuery):
    answer = config.FAQ_ANSWERS.get(callback.data)
    if not answer:
        await callback.answer()
        return
    await callback.message.edit_text(answer, reply_markup=kb_faq_back())
    await callback.answer()


# ==========================================================
# 9. BILDIRISHNOMALAR SOZLAMALARI
# ==========================================================

@router.callback_query(F.data == "notifications")
async def cb_notifications(callback: CallbackQuery):
    settings = db.get_notification_settings(callback.from_user.id)
    await callback.message.edit_text(
        "🔔 <b>BILDIRISHNOMALAR SOZLAMALARI</b>\n\nKerakli bildirishnomalarni yoqing/o'chiring:",
        reply_markup=kb_notifications(settings)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("notif_toggle_"))
async def cb_notif_toggle(callback: CallbackQuery):
    field = callback.data.replace("notif_toggle_", "")
    db.toggle_notification(callback.from_user.id, field)
    settings = db.get_notification_settings(callback.from_user.id)
    await callback.message.edit_reply_markup(reply_markup=kb_notifications(settings))
    await callback.answer("Yangilandi ✅")


# ==========================================================
# PORTFOLIO / ABOUT (qo'shimcha statik bo'limlar)
# ==========================================================

@router.callback_query(F.data == "portfolio")
async def cb_portfolio(callback: CallbackQuery):
    await callback.message.edit_text(
        "📂 <b>LOYIHALARIMIZ</b>\n\n"
        "Biz turli sohalarda 50+ loyihani muvaffaqiyatli amalga oshirganmiz: "
        "Telegram botlar, web saytlar, mobil ilovalar va AI yechimlari.\n\n"
        "Batafsil portfolio uchun: " + config.SUPPORT_USERNAME,
        reply_markup=kb_back_to_menu()
    )
    await callback.answer()


@router.callback_query(F.data == "about")
async def cb_about(callback: CallbackQuery):
    await callback.message.edit_text(
        "🌟 <b>BIZ HAQIMIZDA</b>\n\n"
        "Nexora Guild — freelancerlar, mutaxassislar, startup asoschilari va "
        "mijozlarni AI yordamida birlashtiruvchi raqamli platforma.\n\n"
        '"Kelajakni kutmang — Kelajakni yarating" 🚀',
        reply_markup=kb_back_to_menu()
    )
    await callback.answer()


# ==========================================================
# ADMIN PANEL (inline tugma orqali kirish)
# ==========================================================

@router.callback_query(F.data == "admin")
async def cb_admin_entry(callback: CallbackQuery):
    is_admin_user = db.is_admin(callback.from_user.id) or callback.from_user.id == config.ADMIN_ID

    if not is_admin_user:
        # Oddiy foydalanuvchi uchun — admin bilan bog'lanish
        support_username = config.SUPPORT_USERNAME.lstrip("@")
        await callback.message.edit_text(
            "💬 <b>ADMIN BILAN BOG'LANISH</b>\n\n"
            "Savollaringiz bo'lsa yoki yordam kerak bo'lsa, admin bilan to'g'ridan-to'g'ri bog'lanishingiz mumkin:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✍️ Adminga yozish", url=f"https://t.me/{support_username}")],
                [InlineKeyboardButton(text="⬅️ Asosiy menyu", callback_data="back_to_menu")]
            ])
        )
        await callback.answer()
        return

    await callback.message.edit_text("💬 <b>ADMIN PANEL</b>", reply_markup=kb_admin_panel())
    await callback.answer()


@router.callback_query(F.data == "admin_stats")
async def cb_admin_stats(callback: CallbackQuery):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    text = _build_stats_text()
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Admin panel", callback_data="admin")]
    ]))
    await callback.answer()


def _build_stats_text() -> str:
    users_total = db.count_users()
    orders_total = db.count_orders()
    specs = db.count_specialists()
    avg_rating = db.get_overall_avg_rating()
    return (
        "📊 <b>NEXORA STATISTIKA</b>\n\n"
        f"👥 Jami foydalanuvchilar: {users_total}\n"
        f"📦 Jami buyurtmalar: {orders_total}\n"
        f"👨‍💻 Mutaxassislar: jami {specs['total']} "
        f"(⏳ {specs['pending']} | ✅ {specs['accepted']} | ❌ {specs['rejected']})\n"
        f"⭐ O'rtacha reyting: {avg_rating}/5"
    )


@router.callback_query(F.data == "admin_orders")
async def cb_admin_orders(callback: CallbackQuery):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    orders = db.get_recent_orders(limit=10)
    if not orders:
        text = "📦 Hozircha buyurtmalar yo'q."
    else:
        lines = ["📦 <b>OXIRGI 10 BUYURTMA</b>\n"]
        for o in orders:
            date = o["created_at"][:10] if o.get("created_at") else "—"
            lines.append(f"№{o['id']} — {o['service']} — {status_emoji(o['status'])} — {date}")
        text = "\n".join(lines)
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Admin panel", callback_data="admin")]
    ]))
    await callback.answer()


@router.callback_query(F.data == "admin_broadcast")
async def cb_admin_broadcast_entry(callback: CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id) and callback.from_user.id != config.ADMIN_ID:
        await callback.answer("⛔ Ruxsat yo'q.", show_alert=True)
        return
    await state.set_state(BroadcastForm.waiting_text)
    await callback.message.edit_text(
        "📣 Barcha foydalanuvchilarga yuboriladigan xabar matnini kiriting:",
        reply_markup=kb_cancel()
    )
    await callback.answer()


@router.message(StateFilter(BroadcastForm.waiting_text))
async def msg_broadcast_text(message: Message, state: FSMContext):
    await state.clear()
    text = message.text
    user_ids = db.get_all_user_ids()

    sent, failed = 0, 0
    status_msg = await message.answer(f"📣 Yuborilmoqda... 0/{len(user_ids)}")
    for i, uid in enumerate(user_ids, 1):
        try:
            await bot.send_message(uid, text)
            sent += 1
        except Exception:
            failed += 1
        if i % 25 == 0:
            try:
                await status_msg.edit_text(f"📣 Yuborilmoqda... {i}/{len(user_ids)}")
            except Exception:
                pass
        await asyncio.sleep(0.05)  # rate limitga tushib qolmaslik uchun

    await status_msg.edit_text(
        f"✅ Broadcast yakunlandi!\n\n📨 Yuborildi: {sent}\n❌ Xato: {failed}"
    )


# ==========================================================
# ADMIN BUYRUQLARI (matn komandalari)
# ==========================================================

def _check_admin_command(message: Message) -> bool:
    return db.is_admin(message.from_user.id) or message.from_user.id == config.ADMIN_ID


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if not _check_admin_command(message):
        return
    await message.answer(_build_stats_text())


@router.message(Command("users"))
async def cmd_users(message: Message):
    if not _check_admin_command(message):
        return
    total = db.count_users()
    today = db.count_users_today()
    await message.answer(f"👥 Jami foydalanuvchilar: {total}\n📈 Bugun qo'shilgan: +{today}")


@router.message(Command("specialists"))
async def cmd_specialists_stats(message: Message):
    if not _check_admin_command(message):
        return
    specs = db.count_specialists()
    await message.answer(
        f"👨‍💻 <b>MUTAXASSISLAR</b>\n\n"
        f"Jami: {specs['total']}\n"
        f"⏳ Kutilmoqda: {specs['pending']}\n"
        f"✅ Tasdiqlangan: {specs['accepted']}\n"
        f"❌ Rad etilgan: {specs['rejected']}"
    )


@router.message(Command("orders"))
async def cmd_orders_admin(message: Message):
    if not _check_admin_command(message):
        return
    orders = db.get_recent_orders(limit=10)
    if not orders:
        await message.answer("📦 Hozircha buyurtmalar yo'q.")
        return
    lines = ["📦 <b>OXIRGI 10 BUYURTMA</b>\n"]
    for o in orders:
        date = o["created_at"][:10] if o.get("created_at") else "—"
        lines.append(f"№{o['id']} — {o['service']} — {status_emoji(o['status'])} — {date}")
    await message.answer("\n".join(lines))


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, state: FSMContext):
    if not _check_admin_command(message):
        return
    await state.set_state(BroadcastForm.waiting_text)
    await message.answer("📣 Barcha foydalanuvchilarga yuboriladigan xabar matnini kiriting (/cancel — bekor qilish):")


@router.message(Command("addadmin"))
async def cmd_addadmin(message: Message, command: CommandObject):
    if message.from_user.id != config.ADMIN_ID:
        await message.answer("⛔ Faqat asosiy admin yangi admin qo'sha oladi.")
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Foydalanish: /addadmin <tg_id>")
        return
    new_admin_id = int(command.args.strip())
    user = db.get_user(new_admin_id)
    if not user:
        await message.answer("⚠️ Bu foydalanuvchi botdan hali foydalanmagan (avval /start bosishi kerak).")
        return
    db.add_admin(new_admin_id)
    await message.answer(f"✅ {new_admin_id} endi admin.")
    try:
        await bot.send_message(new_admin_id, "🎉 Sizga admin huquqlari berildi!")
    except Exception:
        pass


@router.message(Command("removeadmin"))
async def cmd_removeadmin(message: Message, command: CommandObject):
    if message.from_user.id != config.ADMIN_ID:
        await message.answer("⛔ Faqat asosiy admin adminni o'chira oladi.")
        return
    if not command.args or not command.args.strip().isdigit():
        await message.answer("Foydalanish: /removeadmin <tg_id>")
        return
    removed_id = int(command.args.strip())
    db.remove_admin(removed_id)
    await message.answer(f"✅ {removed_id} admin huquqlaridan mahrum qilindi.")


@router.message(Command("admins"))
async def cmd_admins_list(message: Message):
    if not _check_admin_command(message):
        return
    admins = db.get_all_admins()
    if not admins:
        await message.answer("Hozircha qo'shimcha adminlar yo'q.")
        return
    lines = ["👑 <b>ADMINLAR RO'YXATI</b>\n"]
    for a in admins:
        lines.append(f"• {a['fullname']} (@{a['username']}) — {a['tg_id']}")
    await message.answer("\n".join(lines))


@router.message(Command("channelpost"))
async def cmd_channelpost(message: Message, state: FSMContext):
    if not _check_admin_command(message):
        return
    await state.set_state(ChannelPostForm.waiting_text)
    await message.answer("📢 Kanalga yuboriladigan xabar matnini kiriting:")


@router.message(StateFilter(ChannelPostForm.waiting_text))
async def msg_channelpost_text(message: Message, state: FSMContext):
    await state.clear()
    try:
        await bot.send_message(
            config.CHANNEL_USERNAME, message.text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🤖 Botga o'tish", url=f"https://t.me/{(await bot.get_me()).username}")]
            ])
        )
        await message.answer("✅ Post kanalga yuborildi.")
    except Exception as e:
        await message.answer(f"❌ Xato: {e}")


@router.message(Command("helpadmin"))
async def cmd_helpadmin(message: Message):
    if not _check_admin_command(message):
        return
    await message.answer(
        "👑 <b>ADMIN BUYRUQLARI</b>\n\n"
        "/admin — Umumiy statistika\n"
        "/users — Foydalanuvchilar soni\n"
        "/specialists — Mutaxassislar statistikasi\n"
        "/orders — Oxirgi 10 buyurtma\n"
        "/broadcast — Hammaga xabar yuborish\n"
        "/addadmin ID — Yangi admin qo'shish\n"
        "/removeadmin ID — Adminni o'chirish\n"
        "/admins — Adminlar ro'yxati\n"
        "/channelpost — Kanalga post yuborish\n"
        "/cancel — Joriy jarayonni bekor qilish\n"
        "/helpadmin — Shu ro'yxat"
    )


# ==========================================================
# 10. KUNLIK STATISTIKA (APScheduler)
# ==========================================================

async def send_daily_stats():
    """Har kuni belgilangan vaqtda barcha adminlarga kunlik hisobot yuboradi."""
    new_users = db.count_users_today()
    new_orders = db.count_orders_today()
    new_specialists = db.count_specialists_today()
    avg_rating = db.get_overall_avg_rating()
    total_users = db.count_users()
    total_orders = db.count_orders()
    today_str = __import__("datetime").datetime.now().strftime("%d.%m.%Y")

    text = (
        "📊 <b>NEXORA KUNLIK HISOBOT</b>\n"
        f"📅 {today_str}\n"
        "─────────────────────\n"
        "BUGUN:\n"
        f"👥 Yangi foydalanuvchilar: +{new_users}\n"
        f"📦 Yangi buyurtmalar: +{new_orders}\n"
        f"👨‍💻 Yangi mutaxassislar: +{new_specialists}\n"
        f"⭐ O'rtacha reyting: {avg_rating}/5\n"
        "─────────────────────\n"
        "JAMI:\n"
        f"👥 Barcha foydalanuvchilar: {total_users}\n"
        f"📦 Barcha buyurtmalar: {total_orders}\n"
        "─────────────────────\n"
        "🚀 Nexora Guild"
    )
    await _notify_admins(text)


async def scheduled_rating_check():
    """Har 30 daqiqada kutilayotgan reytinglarni tekshiradi."""
    await check_pending_ratings()


# ==========================================================
# ANONIM CHAT (MIJOZ <-> MUTAXASSIS)
# ==========================================================

@router.callback_query(F.data.startswith("chat_start_"))
async def cb_chat_start(callback: CallbackQuery):
    order_id = int(callback.data.split("_")[-1])
    order = db.get_order(order_id)
    user_id = callback.from_user.id

    if not order:
        await callback.answer("Buyurtma topilmadi.", show_alert=True)
        return

    if order["client_id"] == user_id:
        role = "client"
        other_party = order.get("assigned_specialist")
        if not other_party:
            await callback.answer(
                "⚠️ Hozircha sizning buyurtmangizga mutaxassis tayinlanmagan. "
                "Admin tayinlagandan keyin chat ishlay boshlaydi.",
                show_alert=True
            )
            return
    elif order.get("assigned_specialist") == user_id:
        role = "specialist"
        other_party = order["client_id"]
    else:
        await callback.answer("⛔ Siz bu buyurtmaga tegishli emassiz.", show_alert=True)
        return

    db.start_chat_session(user_id, order_id, role)
    lang = db.get_user_language(user_id)
    await callback.message.edit_text(
        f"💬 <b>Chat — Buyurtma #{order_id}</b>\n\n{config.t(lang, 'chat_started')}",
    )
    await callback.answer()


@router.message(Command("endchat"))
async def cmd_end_chat(message: Message):
    session = db.get_chat_session(message.from_user.id)
    lang = db.get_user_language(message.from_user.id)
    if not session:
        await message.answer(config.t(lang, "chat_no_session"))
        return
    db.end_chat_session(message.from_user.id)
    await message.answer(config.t(lang, "chat_ended"), reply_markup=kb_back_to_menu())


async def _has_active_chat_no_fsm(message: Message, state: FSMContext) -> bool:
    """Custom filter: foydalanuvchi FSM holatida BO'LMASA va faol chat sessiyasi BO'LSA True qaytaradi.
    Shu tekshiruv filter darajasida bo'lishi shart — aks holda bu handler boshqa
    State-based handlerlarni 'yutib qo'yadi' va ular hech qachon ishlamay qoladi."""
    if message.text and message.text.startswith("/"):
        return False
    current_state = await state.get_state()
    if current_state is not None:
        return False
    session = db.get_chat_session(message.from_user.id)
    return session is not None


@router.message(_has_active_chat_no_fsm)
async def relay_chat_message(message: Message, state: FSMContext):
    """Agar foydalanuvchi faol chat sessiyasida bo'lsa, xabarni ikkinchi tomonga yo'naltiradi.
    _has_active_chat_no_fsm filtri tufayli bu handler FAQAT chat sessiyasi
    aniq mavjud bo'lgandagina chaqiriladi — boshqa hech qaysi handlerga
    (FSM bosqichlari, buyruqlar) ta'sir qilmaydi."""
    session = db.get_chat_session(message.from_user.id)
    order_id = session["active_order_id"]
    other_party = db.get_chat_other_party(order_id, message.from_user.id)

    if not other_party:
        await message.answer("⚠️ Suhbatdosh topilmadi. Chat tugatildi.")
        db.end_chat_session(message.from_user.id)
        return

    db.save_chat_message(order_id, message.from_user.id, session["role"], message.text)

    sender_label = "Mijoz" if session["role"] == "client" else "Mutaxassis"
    try:
        await bot.send_message(
            other_party,
            f"💬 <b>{sender_label}</b> (buyurtma #{order_id}):\n{message.text}"
        )
    except Exception as e:
        logger.warning(f"Chat xabarini yo'naltirishda xato: {e}")
        await message.answer("⚠️ Xabar yetkazilmadi. Suhbatdosh botni bloklagan bo'lishi mumkin.")


# ==========================================================
# INLINE QIDIRUV (mutaxassislik bo'yicha)
# ==========================================================

@router.callback_query(F.data == "search")
async def cb_search_start(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SearchForm.waiting_keyword)
    lang = db.get_user_language(callback.from_user.id)
    await callback.message.edit_text(
        config.t(lang, "search_prompt"),
        reply_markup=kb_cancel()
    )
    await callback.answer()


@router.message(StateFilter(SearchForm.waiting_keyword))
async def msg_search_keyword(message: Message, state: FSMContext):
    await state.clear()
    keyword = message.text.strip()
    lang = db.get_user_language(message.from_user.id)

    results = db.search_specialists_by_keyword(keyword, limit=5)

    if not results:
        await message.answer(config.t(lang, "search_no_results"), reply_markup=kb_back_to_menu())
        return

    lines = [f"🔍 <b>\"{keyword}\" bo'yicha natijalar:</b>\n"]
    for i, s in enumerate(results, 1):
        rating = round(s["avg_rating"], 1) if s["avg_rating"] else 0
        lines.append(
            f"{i}. 👤 {s['fullname']}\n"
            f"   💼 {s['specialty']}\n"
            f"   ⭐ {rating}/5.0  |  {s['review_count']} ta sharh\n"
        )
    await message.answer("\n".join(lines), reply_markup=kb_back_to_menu())


# ==========================================================
# MAIN — BOTNI ISHGA TUSHIRISH
# ==========================================================

async def main():
    db.init_db()
    logger.info("✅ Database tayyor.")

    scheduler = AsyncIOScheduler(timezone="Asia/Tashkent")
    scheduler.add_job(
        send_daily_stats, "cron",
        hour=config.DAILY_REPORT_HOUR, minute=config.DAILY_REPORT_MINUTE
    )
    scheduler.add_job(scheduled_rating_check, "interval", minutes=30)
    scheduler.start()
    logger.info("✅ Scheduler ishga tushdi (kunlik hisobot + reyting tekshiruvi).")

    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("🚀 Bot ishga tushdi...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot to'xtatildi.")