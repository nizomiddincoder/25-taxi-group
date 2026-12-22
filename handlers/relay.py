"""Sodda rejim: botga yoki asosiy guruhga adminlardan boshqa kim yozsa, xabari admin guruhiga boradi.

- Botga (shaxsiy chat) yozilgan hamma xabar -> admin guruhi.
- Asosiy guruhga yozgan oddiy odamning xabari o'chiriladi, adminga yuboriladi va guruhda
  "murojaatingiz qabul qilindi, hozir javob yozishadi" izohi chiqadi.
- Guruh adminlari (va ADMIN_IDS) guruhga cheksiz yoza oladi.
- Admin guruhida xabarga reply qilsa, javob yozgan odamga boradi.
"""
import asyncio
import logging
import time

from aiogram import Bot, F, Router
from aiogram.enums import ContentType
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReactionTypeEmoji,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

import config
import db
import kb
import texts
from texts import e

log = logging.getLogger(__name__)

private = Router()
private.message.filter(F.chat.type == "private")

group = Router()
# lambda: guruhlar ro'yxati panel orqali ish paytida o'zgaradi
group.message.filter(lambda m: m.chat.id in config.MAIN_GROUP_IDS)

admin = Router()

USER_CONTENT = {
    ContentType.TEXT, ContentType.PHOTO, ContentType.VIDEO, ContentType.VOICE,
    ContentType.AUDIO, ContentType.DOCUMENT, ContentType.STICKER, ContentType.ANIMATION,
    ContentType.VIDEO_NOTE, ContentType.CONTACT, ContentType.LOCATION, ContentType.POLL,
}

_admin_cache: dict[tuple[int, int], tuple[bool, float]] = {}
_last_notice: dict[tuple[int, int], float] = {}
_last_ack: dict[int, float] = {}
_tasks: set[asyncio.Task] = set()


def _is_bot_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


def _later(coro) -> None:
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def _is_group_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    if _is_bot_admin(user_id):
        return True
    key = (chat_id, user_id)
    hit = _admin_cache.get(key)
    if hit and time.monotonic() - hit[1] < 60:
        return hit[0]
    m = await bot.get_chat_member(chat_id, user_id)
    ok = m.status in ("creator", "administrator")
    _admin_cache[key] = (ok, time.monotonic())
    return ok


def _body(message: Message) -> str:
    return ((message.text if message.content_type == ContentType.TEXT else message.caption) or "")[:3500]


def _content(message: Message) -> tuple[str, str, str | None]:
    """(turi, matni, file_id) — web paneldagi yozishma tarixi uchun."""
    kind = str(message.content_type.value)
    text = message.text or message.caption or ""
    if message.contact:
        text = message.contact.phone_number
    file_id = message.photo[-1].file_id if message.photo else None
    return kind, text[:4000], file_id


async def _forward_to_admin(bot: Bot, message: Message, source: str) -> None:
    """Xabarni admin guruhiga yuboradi (sarlavha + kerak bo'lsa nusxa), reply uchun bog'laydi."""
    u = message.from_user
    header = (
        f"📩 <b>{source}</b>\n"
        f"{texts.LINE}\n"
        f"👤 <b>Mijoz:</b> {texts.user_link(u.id, u.full_name, u.username)}"
    )
    body = _body(message)
    if body:
        header += f"\n{texts.LINE}\n💬 <b>{e(body)}</b>"
    header += "\n\n↩️ <i>Javob yozish uchun shu xabarga reply qiling.</i>"
    await texts.send_admin(bot, header, u.id, kb.admin_client_kb(u.id))
    if message.content_type != ContentType.TEXT:
        copied = await message.copy_to(config.ADMIN_GROUP_ID)
        await db.link_msg(copied.message_id, u.id)


# ---------- botga yozilgan xabarlar ----------
@private.message(Command("start"))
async def start(message: Message):
    u = message.from_user
    if not _is_bot_admin(u.id):
        await db.touch_user(u.id, u.username, u.full_name, in_bot=True, count=0)
    row = await db.get_user(u.id)
    markup = None
    if not _is_bot_admin(u.id) and not (row and row["phone"]):
        markup = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text=kb.BTN_PHONE, request_contact=True, style="success")]],
            resize_keyboard=True,
            one_time_keyboard=True,
        )
    await message.answer(
        "Assalomu alaykum! 🚖\n\nXabaringizni yozing, admin tez orada javob beradi.",
        reply_markup=markup,
    )


@private.message(F.content_type.in_(USER_CONTENT))
async def from_bot(message: Message, bot: Bot):
    u = message.from_user
    if not u or u.is_bot or _is_bot_admin(u.id):
        return
    phone = None
    if message.contact and message.contact.user_id == u.id:  # faqat o'zining raqami
        phone = texts.parse_phone(message.contact.phone_number)
    await db.touch_user(u.id, u.username, u.full_name, in_bot=True, phone=phone)
    await db.add_message(u.id, True, *_content(message))
    try:
        await _forward_to_admin(bot, message, "BOTDAN XABAR")
    except Exception:
        log.exception("Xabarni adminga yuborib bo'lmadi")
        await message.answer("⚠️ Xabar yuborilmadi, birozdan keyin qayta yozing.")
        return
    if time.monotonic() - _last_ack.get(u.id, 0) > 30:
        _last_ack[u.id] = time.monotonic()
        await message.answer(
            "✅ Murojaatingiz qabul qilindi. Hozir javob yozishadi.",
            reply_markup=ReplyKeyboardRemove() if phone else None,
        )


# ---------- asosiy guruhlar ----------
async def _notice(bot: Bot, message: Message) -> None:
    u = message.from_user
    key = (message.chat.id, u.id)
    if time.monotonic() - _last_notice.get(message.chat.id, 0) < 20:  # guruhga ko'p izoh yig'ilmasin
        return
    _last_notice[message.chat.id] = time.monotonic()
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🤖 Botga yozish",
                    url=f"https://t.me/{config.BOT_USERNAME}",
                    style="primary",
                )
            ]
        ]
    )
    msg = await bot.send_message(
        message.chat.id,
        # ism oddiy matn: havola ham, @nickname ham yo'q (bosib shaxsiysiga kirib bo'lmaydi)
        f"✅ <b>{e(u.full_name)}</b>, murojaatingiz qabul qilindi. Hozir javob yozishadi.",
        reply_markup=markup,
    )

    async def _delete():
        await asyncio.sleep(30)
        try:
            await msg.delete()
        except Exception:
            pass

    _later(_delete())


@group.message(F.content_type.in_(USER_CONTENT))
async def moderate(message: Message, bot: Bot):
    u = message.from_user
    # anonim admin / kanal nomidan yozilganlar va botlar tegilmaydi
    if message.sender_chat or not u or u.is_bot:
        return
    if await _is_group_admin(bot, message.chat.id, u.id):
        return  # guruh adminlari istalgancha yozadi

    if await db.is_blocked(u.id):  # bloklanganning xabari jimgina o'chiriladi
        try:
            await message.delete()
        except Exception:
            pass
        return

    await db.touch_user(u.id, u.username, u.full_name, in_bot=False)
    await db.add_message(u.id, True, *_content(message))

    # o'chirish va adminga yuborish BIR VAQTDA (xabar guruhda bir lahza ham turmasin)
    deleted, sent = await asyncio.gather(
        bot.delete_message(message.chat.id, message.message_id),
        _forward_to_admin(bot, message, f"GURUHDAN XABAR ({message.chat.title})"),
        return_exceptions=True,
    )
    if isinstance(deleted, Exception):
        log.warning("Xabarni o'chirib bo'lmadi (%s): botga 'Xabarlarni o'chirish' huquqi bering", message.chat.id)
    if isinstance(sent, Exception):
        log.error("Guruh xabarini adminga yuborib bo'lmadi: %s", sent)
    await _notice(bot, message)


# Ro'yxatda yo'q guruhdan xabar kelsa, logda ID ni ko'rsatadi
unknown = Router()


def _is_unknown(message: Message) -> bool:
    return message.chat.id != config.ADMIN_GROUP_ID and message.chat.id not in config.MAIN_GROUP_IDS


_warned: set[int] = set()


@unknown.message(F.chat.type.in_({"group", "supergroup"}), _is_unknown)
async def unknown_group(message: Message):
    if message.chat.id not in _warned:
        _warned.add(message.chat.id)
        await db.add_group(message.chat.id, message.chat.title, False)  # web panelda qo'shish mumkin
        log.warning(
            "⚠️ '%s' guruhidan xabar keldi, lekin u (%s) faol guruhlarda yo'q: bot tegmaydi",
            message.chat.title,
            message.chat.id,
        )


# ---------- admin guruhi ----------
def _allowed(user_id: int | None) -> bool:
    return bool(user_id) and (not config.ADMIN_IDS or user_id in config.ADMIN_IDS)


@admin.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Chat ID: <code>{message.chat.id}</code>")


@admin.message(F.chat.id == config.ADMIN_GROUP_ID, F.reply_to_message)
async def reply_to_client(message: Message, bot: Bot):
    if not message.from_user or message.from_user.is_bot or not _allowed(message.from_user.id):
        return
    if message.text and message.text.startswith("/"):
        return
    client_id = await db.linked_client(message.reply_to_message.message_id)
    if not client_id:
        return  # oddiy admin yozishmasi
    try:
        if message.text:
            await bot.send_message(client_id, f"💬 <b>Admin:</b>\n{e(message.text)}")
        else:
            await message.copy_to(client_id)
    except TelegramForbiddenError:
        await message.reply(
            f"⚠️ {texts.user_link(client_id, 'Mijoz')} botni ochmagan, xabar yetmadi. "
            f"Unga to'g'ridan-to'g'ri yozing."
        )
        return
    except Exception:
        log.exception("Javob yuborilmadi")
        await message.reply("⚠️ Xabarni yuborib bo'lmadi.")
        return
    await db.add_message(client_id, False, *_content(message))
    await db.mark_seen(client_id)  # admin guruhidan javob berildi
    try:
        await message.react([ReactionTypeEmoji(emoji="👍")])
    except Exception:
        await message.reply("✅ Yuborildi")


def _cb_allowed(cb: CallbackQuery) -> bool:
    return bool(
        cb.message and cb.message.chat.id == config.ADMIN_GROUP_ID and _allowed(cb.from_user.id)
    )


@admin.callback_query(F.data.startswith("blk:"))
async def block(cb: CallbackQuery):
    if not _cb_allowed(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    uid = int(cb.data.split(":")[1])
    if uid in config.ADMIN_IDS:
        await cb.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
        return
    u = await db.get_user(uid)
    await db.block_user(uid, (u["name"] if u and u["name"] else None) or str(uid))
    await cb.answer("🚫 Bloklandi", show_alert=True)
    try:
        await cb.message.edit_reply_markup(reply_markup=kb.unblock_kb(uid))
    except Exception:
        pass


@admin.callback_query(F.data.startswith("unblk:"))
async def unblock(cb: CallbackQuery):
    if not _cb_allowed(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    uid = int(cb.data.split(":")[1])
    await db.unblock_user(uid)
    await cb.answer("✅ Blokdan chiqarildi")
    try:
        await cb.message.edit_reply_markup(reply_markup=kb.admin_client_kb(uid))
    except Exception:
        pass
