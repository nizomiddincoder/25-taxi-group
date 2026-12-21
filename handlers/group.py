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


@router.message(F.content_type.in_(USER_CONTENT))
async def moderate(message: Message, bot: Bot):
    u = message.from_user
    # anonim admin / kanal nomidan yozilganlar va botlar tegilmaydi
    if message.sender_chat or not u or u.is_bot:
        return
    if await _is_group_admin(bot, message.chat.id, u.id):
        return

    row = await db.get_user(u.id)
    is_driver = bool(row and row["is_driver"])

    # 1) mijoz xabari adminga (shofyorning erkin xabari yuborilmaydi)
    if not is_driver:
        header = (
            f"📩 <b>Guruhdan mijoz xabari</b>\n"
            f"👥 Guruh: {e(message.chat.title)}\n"
            f"👤 {texts.user_link(u.id, u.full_name, u.username)}"
        )
        if row and row["phone"]:
            header += f"\n📞 {e(row['phone'])}"
        try:
            if message.content_type == ContentType.TEXT:
                await bot.send_message(
                    config.ADMIN_GROUP_ID, f"{header}\n\n{e((message.text or '')[:3500])}"
                )
            else:
                await bot.send_message(config.ADMIN_GROUP_ID, header)
                await message.copy_to(config.ADMIN_GROUP_ID)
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
        text = f"🚖 {u.mention_html()}, e'lonni bot orqali bering 👇"
        markup = kb.order_link_kb("trip", "📢 E'lon berish")
    else:
        text = (
            f"✅ {u.mention_html()}, xabaringiz adminga yuborildi.\n"
            f"Buyurtmani tezlashtirish uchun pastdagi tugmani bosing 👇"
        )
        markup = kb.order_link_kb("order", "🚕 Buyurtma berish")
    await _temp_notice(bot, message.chat.id, u.id, text, markup)
