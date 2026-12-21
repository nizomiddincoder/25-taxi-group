"""Asosiy guruhlarni toza ushlash: adminlardan boshqa hamma yozgan xabar adminga
yuboriladi, guruhdan o'chiriladi va yozgan odamga botga olib boradigan tugma beriladi."""
import asyncio
import logging
import time

from aiogram import Bot, F, Router
from aiogram.enums import ContentType
from aiogram.types import InlineKeyboardMarkup, Message

import config
import db
import kb
import texts
import translit
from texts import e

log = logging.getLogger(__name__)

router = Router()
router.message.filter(F.chat.id.in_(config.MAIN_GROUP_IDS))

USER_CONTENT = {
    ContentType.TEXT, ContentType.PHOTO, ContentType.VIDEO, ContentType.VOICE,
    ContentType.AUDIO, ContentType.DOCUMENT, ContentType.STICKER, ContentType.ANIMATION,
    ContentType.VIDEO_NOTE, ContentType.CONTACT, ContentType.LOCATION, ContentType.POLL,
}

_admin_cache: dict[tuple[int, int], tuple[bool, float]] = {}
_last_notice: dict[tuple[int, int], float] = {}
_tasks: set[asyncio.Task] = set()


async def _is_group_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    if user_id in config.ADMIN_IDS:
        return True
    key = (chat_id, user_id)
    hit = _admin_cache.get(key)
    if hit and time.monotonic() - hit[1] < 60:
        return hit[0]
    m = await bot.get_chat_member(chat_id, user_id)
    ok = m.status in ("creator", "administrator")
    _admin_cache[key] = (ok, time.monotonic())
    return ok


async def _temp_notice(
    bot: Bot, chat_id: int, user_id: int, text: str, markup: InlineKeyboardMarkup, seconds: int = 30
) -> None:
    """Tugmali qisqa xabar; bir foydalanuvchiga 60 soniyada 1 marta, keyin o'chadi."""
    key = (chat_id, user_id)
    if time.monotonic() - _last_notice.get(key, 0) < 60:
        return
    _last_notice[key] = time.monotonic()
    msg = await bot.send_message(chat_id, text, reply_markup=markup)

    async def _later():
        await asyncio.sleep(seconds)
        try:
            await msg.delete()
        except Exception:
            pass

    t = asyncio.create_task(_later())
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


# Ro'yxatda yo'q guruhdan xabar kelsa, logda ID ni ko'rsatadi (noto'g'ri ID ni topish uchun)
unknown = Router()
_KNOWN = [*config.MAIN_GROUP_IDS, config.ADMIN_GROUP_ID]
_warned: set[int] = set()


@unknown.message(F.chat.type.in_({"group", "supergroup"}), ~F.chat.id.in_(_KNOWN))
async def unknown_group(message: Message):
    if message.chat.id not in _warned:
        _warned.add(message.chat.id)
        log.warning(
            "⚠️ '%s' guruhidan xabar keldi, lekin uning ID si (%s) MAIN_GROUP_IDS da yo'q: bot bu guruhga tegmaydi",
            message.chat.title,
            message.chat.id,
        )


@router.message(F.content_type.in_(USER_CONTENT))
async def moderate(message: Message, bot: Bot):
    u = message.from_user
    # anonim admin / kanal nomidan yozilganlar va botlar tegilmaydi
    if message.sender_chat or not u or u.is_bot:
        return
    row = await db.get_user(u.id)
    is_driver = bool(row and row["is_driver"])

    # ADMIN_IDS dagilarga tegilmaydi. Guruh adminlari ham, lekin ro'yxatdan o'tgan SHOFYOR bo'lsa
    # (guruh admini bo'lsa ham) hamma qatori guruhga yoza olmaydi.
    if u.id in config.ADMIN_IDS:
        return
    if not is_driver and await _is_group_admin(bot, message.chat.id, u.id):
        return

    # bloklanganlarning xabari jimgina o'chiriladi, adminga bormaydi
    if await db.is_blocked(u.id):
        try:
            await message.delete()
        except Exception:
            pass
        return

    # 1) mijoz xabari adminga (shofyorning erkin xabari yuborilmaydi)
    if not is_driver:
        header = (
            f"📩 <b>GURUHDAN MIJOZ XABARI</b>\n"
            f"{texts.LINE}\n"
            f"👥 <b>Guruh:</b> {e(message.chat.title)}\n"
            f"👤 <b>Mijoz:</b> {texts.user_link(u.id, u.full_name, u.username)}"
        )
        if row and row["phone"]:
            header += f"\n📞 <b>{texts.phones(row)}</b>"
        body_src = (message.text if message.content_type == ContentType.TEXT else message.caption) or ""
        if body_src:  # matn lotin va kirill harfida, qalin
            lat, cyr = translit.both(body_src[:1500])
            header += f"\n{texts.LINE}\n🔤 <b>Lotin:</b>\n<b>{e(lat)}</b>"
            if lat.strip() != cyr.strip():
                header += f"\n\n🔠 <b>Кирилл:</b>\n<b>{e(cyr)}</b>"
        header_tail = "\n\n↩️ <i>Javob yozish uchun shu xabarga reply qiling.</i>"
        try:
            if message.content_type == ContentType.TEXT:
                await texts.send_admin(bot, header + header_tail, u.id, kb.admin_client_kb(u.id))
            else:
                await texts.send_admin(bot, header + header_tail, u.id, kb.admin_client_kb(u.id))
                copied = await message.copy_to(config.ADMIN_GROUP_ID)
                await db.link_msg(copied.message_id, u.id)
        except Exception:
            # adminga yetmadi: xabarni o'chirmaymiz, yo'qolib ketmasin
            log.exception("Mijoz xabarini adminga yuborib bo'lmadi")
            return

    # 2) guruhdan o'chirish
    try:
        await message.delete()
    except Exception:
        log.warning(
            "Xabarni o'chirib bo'lmadi (%s): botga 'Xabarlarni o'chirish' huquqi bering",
            message.chat.id,
        )
        return

    # 3) yozgan odamga botga olib boruvchi tugma
    if is_driver:
        text = (
            f"🚫 {u.mention_html()}, <b>guruhga yozish mumkin emas!</b>\n"
            f"E'lon berish uchun <b>botga yozing</b> 👇"
        )
        markup = kb.order_link_kb("trip", "🤖 Botga yozish (e'lon berish)")
    else:
        text = (
            f"🚫 {u.mention_html()}, <b>guruhga yozish mumkin emas!</b>\n"
            f"✅ Xabaringiz adminga yuborildi. Buyurtma uchun <b>botga yozing</b> 👇"
        )
        markup = kb.order_link_kb("order", "🤖 Botga yozish (buyurtma berish)")
    await _temp_notice(bot, message.chat.id, u.id, text, markup)
