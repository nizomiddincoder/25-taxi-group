"""Guruhlar ro'yxati: bazada saqlanadi, web paneldan boshqariladi."""
from aiogram import Bot, F, Router
from aiogram.types import ChatMemberUpdated

import config
import db
from texts import e

router = Router()


async def reload_groups() -> None:
    """Faol guruhlarni config.MAIN_GROUP_IDS ga yuklaydi (ro'yxat o'sha obyektligicha qoladi)."""
    config.MAIN_GROUP_IDS[:] = [g["chat_id"] for g in await db.list_groups() if g["active"]]


async def load_groups() -> None:
    """Ishga tushganda: .env dagi ID lar boshlang'ich ro'yxat (paneldan chiqarilgani qaytmaydi)."""
    for chat_id in list(config.MAIN_GROUP_IDS):
        await db.add_group(chat_id, None, True)
    await reload_groups()


@router.my_chat_member(F.chat.type.in_({"group", "supergroup"}))
async def bot_membership(event: ChatMemberUpdated, bot: Bot):
    """Botni yangi guruhga qo'shishsa, admin panelda tasdiqlashi uchun ro'yxatga tushadi."""
    chat = event.chat
    if chat.id == config.ADMIN_GROUP_ID:
        return
    status = event.new_chat_member.status
    if status in ("left", "kicked"):
        if await db.get_group(chat.id):
            await db.set_group_active(chat.id, False)
            await reload_groups()
        return
    await db.add_group(chat.id, chat.title, False)
    if chat.id in config.MAIN_GROUP_IDS or status != "administrator":
        return
    await bot.send_message(
        config.ADMIN_GROUP_ID,
        f"➕ Bot yangi guruhda admin bo'ldi: <b>{e(chat.title)}</b>\n"
        "Ro'yxatga qo'shish uchun web panelda «Guruhlar» bo'limini oching.",
    )
