from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

import config

BTN_ORDER = "🚕 Taksi buyurtma qilish"
BTN_TRIP ="📢 E'lon berish (shofyor)"
BTN_MY = "📋 E'lonlarim"
BTN_CANCEL = "❌ Bekor qilish"
BTN_PHONE = "📱 Raqamni yuborish"
BTN_SKIP = "➡️ O'tkazib yuborish"


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_ORDER)],
            [KeyboardButton(text=BTN_TRIP), KeyboardButton(text=BTN_MY)],
        ],
        resize_keyboard=True,
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=BTN_CANCEL)]], resize_keyboard=True)


def skip_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=BTN_SKIP)], [KeyboardButton(text=BTN_CANCEL)]],
        resize_keyboard=True,
    )


def phone_kb(saved: str | None = None) -> ReplyKeyboardMarkup:
    rows = []
    if saved:
        rows.append([KeyboardButton(text=saved)])  # oldingi raqam, bir bosishda
    rows.append([KeyboardButton(text=BTN_PHONE, request_contact=True)])
    rows.append([KeyboardButton(text=BTN_CANCEL)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def name_kb(name: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=name[:60])], [KeyboardButton(text=BTN_CANCEL)]],
        resize_keyboard=True,
    )


def order_link_kb(payload: str, text: str) -> InlineKeyboardMarkup:
    url = f"https://t.me/{config.BOT_USERNAME}?start={payload}"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, url=url)]])


def people_kb(max_n: int = 4) -> ReplyKeyboardMarkup:
    nums = [KeyboardButton(text=str(i)) for i in range(1, min(max_n, 4) + 1)]
    return ReplyKeyboardMarkup(
        keyboard=[nums, [KeyboardButton(text=BTN_CANCEL)]], resize_keyboard=True
    )


def trip_post_kb(trip_id: int) -> InlineKeyboardMarkup:
    url = f"https://t.me/{config.BOT_USERNAME}?start=o_{trip_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🚖 Buyurtma berish", url=url)]]
    )


def admin_review_kb(trip_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Tasdiqlash", callback_data=f"tr_ok:{trip_id}"),
                InlineKeyboardButton(text="❌ Rad etish", callback_data=f"tr_no:{trip_id}"),
            ]
        ]
    )


def admin_trip_kb(trip_id: int) -> InlineKeyboardMarkup:
    """Tasdiqlangan e'lon uchun: guruhlardan o'chirish."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🗑 Guruhdan o'chirish", callback_data=f"tr_del:{trip_id}")]
        ]
    )


def admin_order_kb(order_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🙋 Men qabul qildim", callback_data=f"ord_take:{order_id}")]
        ]
    )


def my_trip_kb(trip_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔒 E'lonni yopish", callback_data=f"tr_close:{trip_id}")]
        ]
    )
