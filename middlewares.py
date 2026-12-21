from aiogram import BaseMiddleware
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReplyKeyboardMarkup

import db
import translit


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


class ScriptRequestMiddleware(BaseRequestMiddleware):
    """Foydalanuvchi kirill harfini tanlagan bo'lsa, unga ketadigan botning matn va tugmalarini
    (faqat shaxsiy chatlarda) lotindan kirillga o'giradi."""

    async def __call__(self, make_request, bot, method):
        chat_id = getattr(method, "chat_id", None)
        if isinstance(chat_id, int) and chat_id > 0 and await db.get_lang(chat_id) == "cyr":
            update = {}
            for field in ("text", "caption"):
                val = getattr(method, field, None)
                if isinstance(val, str) and val:
                    update[field] = translit.html_to_cyr(val)
            markup = getattr(method, "reply_markup", None)
            if isinstance(markup, (InlineKeyboardMarkup, ReplyKeyboardMarkup)):
                update["reply_markup"] = _convert_markup(markup)
            if update:
                method = method.model_copy(update=update)
        return await make_request(bot, method)


def _convert_markup(markup):
    attr = "inline_keyboard" if isinstance(markup, InlineKeyboardMarkup) else "keyboard"
    rows = [
        [btn.model_copy(update={"text": translit.to_cyr(btn.text)}) for btn in row]
        for row in getattr(markup, attr)
    ]
    return markup.model_copy(update={attr: rows})
