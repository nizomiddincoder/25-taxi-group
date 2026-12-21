from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message

import db


class BlockMiddleware(BaseMiddleware):
    """Bloklangan foydalanuvchining botdagi (shaxsiy chat) barcha harakatlarini to'xtatadi."""

    async def __call__(self, handler, event, data):
        user = event.from_user
        chat = event.chat if isinstance(event, Message) else (
            event.message.chat if isinstance(event, CallbackQuery) and event.message else None
        )
        if user and chat and chat.type == "private" and await db.is_blocked(user.id):
            if isinstance(event, Message):
                await event.answer("🚫 Siz bloklangansiz.")
            else:
                await event.answer("🚫 Siz bloklangansiz.", show_alert=True)
            return None
        return await handler(event, data)
