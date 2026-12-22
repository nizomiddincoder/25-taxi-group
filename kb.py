"""Tugmalar. Ranglar (Bot API `style`): success = yashil, primary = ko'k, danger = qizil."""
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

import config

GREEN, BLUE, RED = "success", "primary", "danger"

BTN_ORDER = "🚕 Taksi buyurtma qilish"
BTN_TRIP = "📢 E'lon berish (shofyor)"
BTN_MY = "📋 E'lonlarim"
BTN_CANCEL = "❌ Bekor qilish"
BTN_PHONE = "📱 Raqamni yuborish"
BTN_SKIP = "➡️ O'tkazib yuborish"
BTN_PROFILE = "👤 Profilim"
BTN_REMOVE = "🗑 Raqamni o'chirish"
BTN_LAT = "🇺🇿 O'zbekcha (lotin)"
BTN_CYR = "🇺🇿 Ўзбекча (кирилл)"


def variants(btn: str) -> list[str]:
    """Tugma matni lotinda va kirillda (kirill tanlagan foydalanuvchi shuni yuboradi)."""
    import translit

    return [btn, translit.to_cyr(btn)]


def is_btn(text: str | None, btn: str) -> bool:
    return bool(text) and text in variants(btn)


def _b(text: str, style: str | None = None, **kw) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, style=style, **kw)


def _k(text: str, style: str | None = None, **kw) -> KeyboardButton:
    return KeyboardButton(text=text, style=style, **kw)


# ---------- pastdagi (reply) tugmalar ----------
def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [_k(BTN_ORDER, GREEN)],
            [_k(BTN_TRIP, BLUE), _k(BTN_MY, BLUE)],
            [_k(BTN_PROFILE, BLUE)],
        ],
        resize_keyboard=True,
    )


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[_k(BTN_CANCEL, RED)]], resize_keyboard=True)


def skip_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[_k(BTN_SKIP, BLUE)], [_k(BTN_CANCEL, RED)]], resize_keyboard=True
    )


def phone_kb(saved: str | None = None) -> ReplyKeyboardMarkup:
    rows = []
    if saved:
        rows.append([_k(saved, BLUE)])  # oldingi raqam, bir bosishda
    rows.append([_k(BTN_PHONE, GREEN, request_contact=True)])
    rows.append([_k(BTN_CANCEL, RED)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def name_kb(name: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[_k(name[:60], GREEN)], [_k(BTN_CANCEL, RED)]], resize_keyboard=True
    )


def lang_kb() -> ReplyKeyboardMarkup:
    """Til tanlash (har ikki yozuvda yozilgan, o'zgarmaydi)."""
    return ReplyKeyboardMarkup(
        keyboard=[[_k(BTN_LAT, GREEN)], [_k(BTN_CYR, GREEN)]], resize_keyboard=True
    )


def phone2_kb(allow_remove: bool = False) -> ReplyKeyboardMarkup:
    rows = [[_k(BTN_SKIP, BLUE)]] if not allow_remove else [[_k(BTN_REMOVE, RED)]]
    rows.append([_k(BTN_CANCEL, RED)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def profile_kb(is_driver: bool, has_profile: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_profile:
        rows.append(
            [
                _b("✏️ Ism", BLUE, callback_data="pf:name"),
                _b("📞 Telefon", BLUE, callback_data="pf:phone"),
            ]
        )
        rows.append([_b("➕ Qo'shimcha raqam", GREEN, callback_data="pf:phone2")])
        if is_driver:
            rows.append([_b("🚘 Mashina", BLUE, callback_data="pf:car")])
        rows.append(
            [
                _b(
                    "🙋 Mijoz bo'lish" if is_driver else "🚖 Shofyor bo'lish",
                    RED if is_driver else GREEN,
                    callback_data="pf:role",
                )
            ]
        )
    rows.append(
        [
            _b("🔤 Lotin", GREEN, callback_data="pf:lang:lat"),
            _b("🔠 Кирилл", GREEN, callback_data="pf:lang:cyr"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def role_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _b("✅ Ha, mijoz bo'laman", RED, callback_data="pf:role_yes"),
                _b("↩️ Yo'q", GREEN, callback_data="pf:role_no"),
            ]
        ]
    )


def people_kb(max_n: int = 4) -> ReplyKeyboardMarkup:
    nums = [_k(str(i), BLUE) for i in range(1, min(max_n, 4) + 1)]
    return ReplyKeyboardMarkup(keyboard=[nums, [_k(BTN_CANCEL, RED)]], resize_keyboard=True)


# ---------- xabar ostidagi (inline) tugmalar ----------
def order_link_kb(payload: str, text: str) -> InlineKeyboardMarkup:
    """Guruhdan botga olib boruvchi tugma. 'trip' (shofyor) ko'k, qolgani (buyurtma) yashil."""
    url = f"https://t.me/{config.BOT_USERNAME}?start={payload}"
    style = BLUE if payload == "trip" else GREEN
    return InlineKeyboardMarkup(inline_keyboard=[[_b(text, style, url=url)]])


def trip_post_kb(trip_id: int) -> InlineKeyboardMarkup:
    url = f"https://t.me/{config.BOT_USERNAME}?start=o_{trip_id}"
    return InlineKeyboardMarkup(inline_keyboard=[[_b("🚖 Buyurtma berish", GREEN, url=url)]])


def admin_review_kb(trip_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _b("✅ Tasdiqlash", GREEN, callback_data=f"tr_ok:{trip_id}"),
                _b("❌ Rad etish", RED, callback_data=f"tr_no:{trip_id}"),
            ]
        ]
    )


def admin_trip_kb(trip_id: int) -> InlineKeyboardMarkup:
    """Tasdiqlangan e'lon uchun: guruhlardan o'chirish."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[_b("🗑 Guruhdan o'chirish", RED, callback_data=f"tr_del:{trip_id}")]]
    )


def admin_order_kb(order_id: int, client_id: int, with_assign: bool) -> InlineKeyboardMarkup:
    rows = [[_b("🙋 Men qabul qildim", GREEN, callback_data=f"ord_take:{order_id}")]]
    if with_assign:
        rows.append([_b("🚖 Shofyor biriktirish", BLUE, callback_data=f"ord_assign:{order_id}")])
    rows.append([_b("🚫 Mijozni bloklash", RED, callback_data=f"blk:{client_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_order_next_kb(order_id: int, with_assign: bool) -> InlineKeyboardMarkup:
    """Buyurtma qabul qilingandan keyin."""
    rows = []
    if with_assign:
        rows.append([_b("🚖 Shofyor biriktirish", BLUE, callback_data=f"ord_assign:{order_id}")])
    rows.append(
        [
            _b("✅ Bajarildi", GREEN, callback_data=f"ord_done:{order_id}"),
            _b("❌ Bekor qilish", RED, callback_data=f"ord_cancel:{order_id}"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_client_kb(client_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _b("👤 Kartochka", BLUE, callback_data=f"p:u:{client_id}"),
                _b("🚫 Bloklash", RED, callback_data=f"blk:{client_id}"),
            ]
        ]
    )


def unblock_kb(user_id: int, from_list: bool = False) -> InlineKeyboardMarkup:
    suffix = ":l" if from_list else ""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_b("✅ Blokdan chiqarish", GREEN, callback_data=f"unblk:{user_id}{suffix}")]
        ]
    )


def admin_panel_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _b("📋 Ochiq buyurtmalar", BLUE, callback_data="adm:orders"),
                _b("📊 Statistika", BLUE, callback_data="adm:stats"),
            ],
            [
                _b("🚖 Shofyorlar", BLUE, callback_data="adm:drivers"),
                _b("🚫 Bloklanganlar", RED, callback_data="adm:blocked"),
            ],
        ]
    )


def drivers_pick_kb(order_id: int, drivers) -> InlineKeyboardMarkup:
    """Buyurtmaga shofyor tanlash (2 ustun)."""
    btns = [
        _b(f"🚖 {d['name'][:18]}", BLUE, callback_data=f"ord_set:{order_id}:{d['tg_id']}")
        for d in drivers
    ]
    rows = [btns[i : i + 2] for i in range(0, len(btns), 2)]
    rows.append([_b("⬅️ Orqaga", RED, callback_data=f"ord_back:{order_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def drivers_block_kb(drivers) -> InlineKeyboardMarkup:
    rows = [
        [_b(f"🚫 {d['name'][:30]}", RED, callback_data=f"blk:{d['tg_id']}")] for d in drivers
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def blocked_kb(blocked) -> InlineKeyboardMarkup:
    rows = [
        [_b(f"✅ {(b['name'] or str(b['tg_id']))[:30]}", GREEN, callback_data=f"unblk:{b['tg_id']}:l")]
        for b in blocked
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def my_trip_kb(trip_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_b("🔒 E'lonni yopish", RED, callback_data=f"tr_close:{trip_id}")]]
    )
