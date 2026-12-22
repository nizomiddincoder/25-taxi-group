"""Admin paneli: reklamalar, guruhlar, shofyorlar, mijozlar, qidiruv, yozishma va statistika.

/admin admin guruhida (ADMIN_IDS bo'sh bo'lsa guruhdagi hamma), yoki ADMIN_IDS dagi odam uchun
botning shaxsiy chatida ham ishlaydi.
"""
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    ChatMemberUpdated,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

import config
import db
import texts
from handlers import autopost
from texts import e

log = logging.getLogger(__name__)

router = Router()

PAGE = 8
CAPTION_LIMIT = 1024  # Telegram: rasm ostidagi matn chegarasi
INTERVALS = (2, 4, 6, 12)


class Ask(StatesGroup):
    """Admindan javob kutish: savol-xabarga reply qilinadi."""

    message = State()  # foydalanuvchiga xabar
    ad = State()  # yangi reklama
    car = State()
    phone = State()
    search = State()


# ---------- ruxsat ----------
def _allowed_in(chat, user_id: int | None) -> bool:
    if not user_id:
        return False
    if chat.id == config.ADMIN_GROUP_ID:
        return not config.ADMIN_IDS or user_id in config.ADMIN_IDS
    return chat.type == "private" and user_id in config.ADMIN_IDS


def _msg_allowed(message: Message) -> bool:
    # anonim admin: xabar admin guruhining o'z nomidan keladi
    if message.chat.id == config.ADMIN_GROUP_ID and message.sender_chat:
        return message.sender_chat.id == message.chat.id
    u = message.from_user
    return bool(u) and not u.is_bot and _allowed_in(message.chat, u.id)


def _cb_allowed(cb: CallbackQuery) -> bool:
    return bool(cb.message) and _allowed_in(cb.message.chat, cb.from_user.id)


router.callback_query.filter(F.data.startswith("p:"))


# ---------- yordamchilar ----------
def _btn(text: str, data: str, style: str | None = None) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data, style=style)


def _kb(*rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[r for r in rows if r])


BACK = [_btn("⬅️ Menyu", "p:home")]


async def _show(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    """Panel xabarini joyida yangilaydi; rasmli xabar bo'lsa yangisini yuboradi."""
    try:
        if cb.message.photo:
            await cb.message.answer(text, reply_markup=markup)
        else:
            await cb.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as ex:
        if "not modified" not in str(ex):
            raise


async def _ask(cb: CallbackQuery, state: FSMContext, st: State, question: str, **data) -> None:
    """Savol beradi. Faqat shu savolga reply qilingan javob qabul qilinadi (adashib ketmasin)."""
    msg = await cb.message.answer(
        f"{cb.from_user.mention_html()}, {question}\n\n<i>Shu xabarga reply qiling. Bekor qilish: /cancel</i>",
        reply_markup=ForceReply(selective=True),
    )
    await state.set_state(st)
    await state.set_data({"prompt": msg.message_id, **data})
    await cb.answer()


async def _is_answer(message: Message, state: FSMContext) -> bool:
    reply = message.reply_to_message
    return bool(reply) and reply.message_id == (await state.get_data()).get("prompt")


def _when(value: str | None) -> str:
    """Bazadagi UTC vaqtni O'zbekiston vaqtida ko'rsatadi."""
    if not value:
        return "—"
    from datetime import datetime, timedelta

    return (datetime.fromisoformat(value) + timedelta(hours=5)).strftime("%d.%m.%Y %H:%M")


# ---------- bosh menyu ----------
def _home_kb() -> InlineKeyboardMarkup:
    return _kb(
        [_btn("📢 Reklamalar", "p:ads", "success"), _btn("👥 Guruhlar", "p:groups", "primary")],
        [_btn("🚖 Shofyorlar", "p:list:1:0", "primary"), _btn("🙋 Mijozlar", "p:list:0:0", "primary")],
        [_btn("🔎 Qidirish", "p:search"), _btn("🚫 Bloklanganlar", "p:blocked", "danger")],
        [_btn("📊 Statistika", "p:stats")],
    )


HOME_TEXT = "🛠 <b>Admin paneli</b>"


@router.message(Command("admin"), _msg_allowed)
async def open_panel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(HOME_TEXT, reply_markup=_home_kb())


@router.message(Command("cancel"), _msg_allowed)
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=_home_kb())


@router.callback_query(F.data == "p:home")
async def home(cb: CallbackQuery, state: FSMContext):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    await state.clear()
    await _show(cb, HOME_TEXT, _home_kb())
    await cb.answer()


@router.callback_query(F.data == "p:stats")
async def stats(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    s = await db.panel_stats()
    await _show(
        cb,
        "📊 <b>Statistika</b>\n\n"
        f"🙋 Mijozlar: <b>{s['clients']}</b>\n"
        f"🚖 Shofyorlar: <b>{s['drivers']}</b>\n"
        f"🆕 Bugun qo'shilgan: <b>{s['new_today']}</b>\n"
        f"🚫 Bloklanganlar: <b>{s['blocked']}</b>\n"
        f"👥 Faol guruhlar: <b>{s['groups']}</b>\n"
        f"📢 Yoqilgan reklamalar: <b>{s['ads']}</b>",
        _kb(BACK),
    )
    await cb.answer()


# ---------- reklamalar ----------
def _plain(html_text: str) -> str:
    import html
    import re

    return html.unescape(re.sub(r"<[^>]+>", "", html_text)).strip()


async def _ads_view() -> tuple[str, InlineKeyboardMarkup]:
    ads = await db.list_ads()
    on = await autopost.is_on()
    hours = await autopost.interval_hours()
    enabled = sum(a["enabled"] for a in ads)
    if not on:
        state = "⏹ Avtopost to'xtatilgan"
    elif not enabled:
        state = "Yoqilgan reklama yo'q, hech narsa chiqmaydi"
    else:
        left = await autopost.seconds_left()
        state = f"🟢 Keyingisi {left // 3600} soat {left % 3600 // 60} daqiqadan keyin"
    text = (
        f"📢 <b>Reklamalar</b>\n\nHar <b>{hours} soatda</b> bitta reklama chiqadi, "
        f"bir nechta bo'lsa navbat bilan.\n{state}"
    )
    rows = [
        [_btn(f"{'🟢' if a['enabled'] else '⚪️'} {_plain(a['text'])[:30] or 'Rasm'}", f"p:ad:{a['id']}")]
        for a in ads
    ]
    rows.append([_btn("➕ Yangi reklama", "p:adnew", "success")])
    rows.append([_btn(f"{'✅ ' if h == hours else ''}{h} soat", f"p:int:{h}") for h in INTERVALS])
    rows.append(
        [_btn("⏹ Avtopostni to'xtatish", "p:auto:0", "danger")]
        if on
        else [_btn("▶️ Avtopostni yoqish", "p:auto:1", "success")]
    )
    rows.append(BACK)
    return text, _kb(*rows)


@router.callback_query(F.data == "p:ads")
async def ads(cb: CallbackQuery, state: FSMContext):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    await state.clear()
    await _show(cb, *await _ads_view())
    await cb.answer()


@router.callback_query(F.data.startswith("p:int:") | F.data.startswith("p:auto:"))
async def ads_setting(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    _, kind, value = cb.data.split(":")
    await db.set_setting("interval_hours" if kind == "int" else "autopost_on", value)
    await _show(cb, *await _ads_view())
    await cb.answer("Saqlandi")


def _ad_kb(ad) -> InlineKeyboardMarkup:
    i = ad["id"]
    return _kb(
        [_btn("📤 Hozir yuborish", f"p:adsend:{i}", "success")],
        [
            _btn("⏸ O'chirib qo'yish" if ad["enabled"] else "▶️ Yoqish", f"p:adtoggle:{i}", "primary"),
            _btn("🗑 O'chirish", f"p:addel:{i}", "danger"),
        ],
        [_btn("⬅️ Reklamalar", "p:ads")],
    )


async def _preview(message: Message, ad) -> None:
    """Reklamani guruhda qanday chiqsa, shunday ko'rsatadi."""
    if ad["photo_id"]:
        await message.answer_photo(ad["photo_id"], caption=ad["text"] or None, reply_markup=_ad_kb(ad))
    else:
        await message.answer(ad["text"], reply_markup=_ad_kb(ad))


@router.callback_query(F.data.startswith("p:ad:"))
async def ad_card(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    ad = await db.get_ad(int(cb.data.split(":")[2]))
    if not ad:
        return await cb.answer("Bu reklama o'chirilgan.", show_alert=True)
    await _preview(cb.message, ad)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^p:(adsend|adtoggle|addel|addelok):\d+$"))
async def ad_action(cb: CallbackQuery, bot: Bot):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    _, action, raw = cb.data.split(":")
    ad = await db.get_ad(int(raw))
    if not ad:
        return await cb.answer("Bu reklama o'chirilgan.", show_alert=True)
    if action == "adsend":
        await cb.answer("Yuborilmoqda...")
        sent = await autopost.send_ad(bot, ad)
        await cb.message.answer(f"📤 {sent}/{len(config.MAIN_GROUP_IDS)} guruhga chiqdi.")
    elif action == "adtoggle":
        await db.set_ad_enabled(ad["id"], not ad["enabled"])
        await cb.message.edit_reply_markup(reply_markup=_ad_kb(await db.get_ad(ad["id"])))
        await cb.answer("O'chirib qo'yildi" if ad["enabled"] else "Yoqildi")
    elif action == "addel":  # tasodifan bosilmasin: avval tasdiq so'raymiz
        await cb.message.edit_reply_markup(
            reply_markup=_kb(
                [
                    _btn("🗑 Ha, o'chirilsin", f"p:addelok:{ad['id']}", "danger"),
                    _btn("↩️ Yo'q", f"p:adkeep:{ad['id']}"),
                ]
            )
        )
        await cb.answer()
    else:
        await db.delete_ad(ad["id"])
        await cb.message.edit_reply_markup(reply_markup=_kb([_btn("⬅️ Reklamalar", "p:ads")]))
        await cb.answer("🗑 Reklama o'chirildi", show_alert=True)


@router.callback_query(F.data.startswith("p:adkeep:"))
async def ad_keep(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    ad = await db.get_ad(int(cb.data.split(":")[2]))
    if ad:
        await cb.message.edit_reply_markup(reply_markup=_ad_kb(ad))
    await cb.answer()


async def _save_ad(src: Message, answer_to: Message) -> bool:
    """Xabarni reklama qilib saqlaydi. Yaroqsiz bo'lsa sababini aytib, False qaytaradi."""
    if not (src.photo or src.text):
        await answer_to.reply("Rasmni matni bilan bitta xabar qilib yuboring (yoki faqat matn).")
        return False
    # len() emas: Telegram uzunlikni UTF-16 da o'lchaydi (emoji 2 ta hisoblanadi)
    size = len((src.caption or "").encode("utf-16-le")) // 2
    if src.photo and size > CAPTION_LIMIT:
        await answer_to.reply(
            f"⚠️ Matn juda uzun: {size} belgi. Rasm ostiga ko'pi bilan {CAPTION_LIMIT} belgi sig'adi."
        )
        return False
    photo_id = src.photo[-1].file_id if src.photo else None
    text = src.html_text if (src.text or src.caption) else ""
    ad_id = await db.add_ad(photo_id, text)
    await answer_to.reply("✅ Reklama saqlandi. Bot uni navbati bilan o'zi chiqaradi. Ko'rinishi:")
    await _preview(answer_to, await db.get_ad(ad_id))
    return True


@router.callback_query(F.data == "p:adnew")
async def ad_new(cb: CallbackQuery, state: FSMContext):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    await _ask(cb, state, Ask.ad, "reklamani yuboring: rasm va matn <b>bitta xabarda</b>.")


@router.message(Ask.ad, _msg_allowed, _is_answer)
async def ad_received(message: Message, state: FSMContext):
    if await _save_ad(message, message):
        await state.clear()


@router.message(Command("post"), _msg_allowed)
async def post_shortcut(message: Message):
    """Tayyor xabarga reply qilib /post: reklamaga qo'shadi."""
    if not message.reply_to_message:
        await message.reply("Reklama bo'ladigan xabarga reply qilib /post yozing, yoki /admin → Reklamalar.")
        return
    await _save_ad(message.reply_to_message, message)


# ---------- guruhlar ----------
async def load_groups() -> None:
    """Bazadagi faol guruhlarni config.MAIN_GROUP_IDS ga yuklaydi (ro'yxat o'sha obyektligicha qoladi)."""
    for chat_id in list(config.MAIN_GROUP_IDS):
        await db.add_group(chat_id, None, True)
    await _reload_groups()


async def _reload_groups() -> None:
    config.MAIN_GROUP_IDS[:] = [g["chat_id"] for g in await db.list_groups() if g["active"]]


async def _groups_view() -> tuple[str, InlineKeyboardMarkup]:
    rows = []
    for g in await db.list_groups():
        name = (g["title"] or str(g["chat_id"]))[:30]
        if g["active"]:
            rows.append([_btn(f"🟢 {name}", f"p:grp:{g['chat_id']}")])
        else:
            rows.append([_btn(f"➕ Qo'shish: {name}", f"p:gon:{g['chat_id']}", "success")])
    rows.append(BACK)
    text = (
        "👥 <b>Guruhlar</b>\n\n🟢 faol guruhlarga reklama chiqadi va yozilgan xabarlar tozalanadi.\n\n"
        "Yangi guruh qo'shish: botni o'sha guruhga <b>admin</b> qiling, u shu ro'yxatda paydo bo'ladi."
    )
    return text, _kb(*rows)


@router.callback_query(F.data == "p:groups")
async def groups(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    await _show(cb, *await _groups_view())
    await cb.answer()


@router.callback_query(F.data.startswith("p:grp:"))
async def group_card(cb: CallbackQuery, bot: Bot):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    chat_id = int(cb.data.split(":")[2])
    g = await db.get_group(chat_id)
    if not g:
        return await cb.answer("Guruh topilmadi.", show_alert=True)
    try:
        me = await bot.get_chat_member(chat_id, bot.id)
        status = "✅ Bot admin" if me.status in ("administrator", "creator") else "⚠️ Bot admin emas"
        if me.status == "administrator" and not me.can_delete_messages:
            status = "⚠️ Botda xabar o'chirish huquqi yo'q"
        count = await bot.get_chat_member_count(chat_id)
        status += f"\n👤 A'zolar: <b>{count}</b>"
    except Exception:
        status = "❌ Bot bu guruhni ko'ra olmayapti"
    await _show(
        cb,
        f"👥 <b>{e(g['title'] or chat_id)}</b>\n<code>{chat_id}</code>\n\n{status}",
        _kb(
            [_btn("➖ Ro'yxatdan chiqarish", f"p:goff:{chat_id}", "danger")],
            [_btn("⬅️ Guruhlar", "p:groups")],
        ),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("p:gon:") | F.data.startswith("p:goff:"))
async def group_toggle(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    _, action, raw = cb.data.split(":")
    chat_id, active = int(raw), action == "gon"
    if chat_id == config.ADMIN_GROUP_ID:
        return await cb.answer("Bu admin guruhi.", show_alert=True)
    await db.set_group_active(chat_id, active)
    await _reload_groups()
    await _show(cb, *await _groups_view())
    await cb.answer("Qo'shildi" if active else "Chiqarildi")



@router.my_chat_member(F.chat.type.in_({"group", "supergroup"}))
async def bot_membership(event: ChatMemberUpdated, bot: Bot):
    """Botni yangi guruhga qo'shishsa, admin tasdiqlashi uchun ro'yxatga tushadi."""
    chat = event.chat
    if chat.id == config.ADMIN_GROUP_ID:
        return
    status = event.new_chat_member.status
    if status in ("left", "kicked"):
        if await db.get_group(chat.id):
            await db.set_group_active(chat.id, False)
            await _reload_groups()
        return
    await db.add_group(chat.id, chat.title, False)
    if chat.id in config.MAIN_GROUP_IDS or status != "administrator":
        return
    await bot.send_message(
        config.ADMIN_GROUP_ID,
        f"➕ Bot yangi guruhda admin bo'ldi: <b>{e(chat.title)}</b>\nRo'yxatga qo'shilsinmi?",
        reply_markup=_kb([_btn("➕ Qo'shish", f"p:gon:{chat.id}", "success")]),
    )


# ---------- shofyorlar va mijozlar ----------
def _user_row(u) -> list[InlineKeyboardButton]:
    icon = "🚖" if u["is_driver"] else "🙋"
    label = f"{icon} {u['name'] or u['tg_id']}"
    if u["phone"]:
        label += f" · {u['phone']}"
    return [_btn(label[:60], f"p:u:{u['tg_id']}")]


@router.callback_query(F.data.startswith("p:list:"))
async def user_list(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    _, _, flag, page = cb.data.split(":")
    is_driver, page = flag == "1", int(page)
    total = await db.count_users(is_driver)
    pages = max(1, (total + PAGE - 1) // PAGE)
    page = min(page, pages - 1)
    rows = [_user_row(u) for u in await db.page_users(is_driver, page * PAGE, PAGE)]
    nav = []
    if page > 0:
        nav.append(_btn("◀️", f"p:list:{flag}:{page - 1}"))
    if page < pages - 1:
        nav.append(_btn("▶️", f"p:list:{flag}:{page + 1}"))
    title = "🚖 <b>Shofyorlar</b>" if is_driver else "🙋 <b>Mijozlar</b>"
    hint = ""
    if is_driver and not total:
        hint = "\n\nShofyor qo'shish: Mijozlar ro'yxatidan odamni ochib, «Shofyor qilish» ni bosing."
    await _show(cb, f"{title}: {total} ta ({page + 1}/{pages}){hint}", _kb(*rows, nav, BACK))
    await cb.answer()


async def _card(uid: int) -> tuple[str, InlineKeyboardMarkup] | None:
    u = await db.get_user(uid)
    if not u:
        return None
    blocked = await db.is_blocked(uid)
    role = "🚖 Shofyor" if u["is_driver"] else "🙋 Mijoz"
    lines = [
        f"{role}: {texts.user_link(uid, u['name'] or str(uid), u['username'])}",
        f"🆔 <code>{uid}</code>",
        f"📞 Telefon: <b>{texts.phones(u) or '—'}</b>",
    ]
    if u["is_driver"]:
        lines.append(f"🚘 Mashina: <b>{e(u['car']) or '—'}</b>")
    lines += [
        f"💬 Xabarlar soni: {u['msgs']}",
        f"📅 Birinchi: {_when(u['created_at'])}",
        f"🕒 Oxirgi: {_when(u['last_seen'])}",
    ]
    if not u["started"]:
        lines.append("\n⚠️ Botni ochmagan: unga bot orqali yozib bo'lmaydi.")
    if blocked:
        lines.append("\n🚫 <b>Bloklangan</b>")
    markup = _kb(
        [_btn("✍️ Xabar yozish", f"p:write:{uid}", "success")],
        [
            _btn("🙋 Mijoz qilish" if u["is_driver"] else "🚖 Shofyor qilish", f"p:role:{uid}", "primary"),
            _btn("📞 Telefon", f"p:phone:{uid}"),
        ],
        [_btn("🚘 Mashina", f"p:car:{uid}")] if u["is_driver"] else [],
        [
            _btn("✅ Blokdan chiqarish", f"p:unblock:{uid}", "success")
            if blocked
            else _btn("🚫 Bloklash", f"p:block:{uid}", "danger")
        ],
        [_btn("⬅️ Ro'yxat", f"p:list:{int(u['is_driver'])}:0"), *BACK],
    )
    return "\n".join(lines), markup


@router.callback_query(F.data.startswith("p:u:"))
async def user_card(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    card = await _card(int(cb.data.split(":")[2]))
    if not card:
        return await cb.answer("Bu odam bazada yo'q.", show_alert=True)
    # xabar ostidagi tugmadan ochilsa, asl xabar o'zgarmasin
    if cb.message.text and cb.message.text.startswith("📩"):
        await cb.message.answer(card[0], reply_markup=card[1])
    else:
        await _show(cb, *card)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^p:(role|block|unblock):\d+$"))
async def user_action(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    _, action, raw = cb.data.split(":")
    uid = int(raw)
    u = await db.get_user(uid)
    if not u:
        return await cb.answer("Bu odam bazada yo'q.", show_alert=True)
    if action == "role":
        await db.set_is_driver(uid, not u["is_driver"])
    elif action == "block":
        if uid in config.ADMIN_IDS:
            return await cb.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
        await db.block_user(uid, u["name"] or str(uid))
    else:
        await db.unblock_user(uid)
    await _show(cb, *await _card(uid))
    await cb.answer("Saqlandi")


@router.callback_query(F.data == "p:blocked")
async def blocked(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    items = await db.list_blocked()
    rows = [[_btn(f"🚫 {(b['name'] or b['tg_id'])}"[:60], f"p:unbl:{b['tg_id']}")] for b in items]
    text = "🚫 <b>Bloklanganlar</b> (chiqarish uchun bosing)" if items else "🚫 Bloklanganlar yo'q."
    await _show(cb, text, _kb(*rows, BACK))
    await cb.answer()


@router.callback_query(F.data.startswith("p:unbl:"))
async def unblock_from_list(cb: CallbackQuery):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    await db.unblock_user(int(cb.data.split(":")[2]))
    await blocked(cb)


# ---------- qidiruv, telefon, mashina ----------
@router.callback_query(F.data == "p:search")
async def search(cb: CallbackQuery, state: FSMContext):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    await _ask(cb, state, Ask.search, "ism, telefon, @username yoki mashina raqamini yozing.")


@router.message(Ask.search, F.text, _msg_allowed, _is_answer)
async def search_received(message: Message, state: FSMContext):
    await state.clear()
    found = await db.search_users(message.text)
    text = f"🔎 Topildi: {len(found)} ta" if found else "🔎 Hech kim topilmadi."
    await message.answer(text, reply_markup=_kb(*[_user_row(u) for u in found], BACK))


@router.callback_query(F.data.regexp(r"^p:(phone|car):\d+$"))
async def edit_field(cb: CallbackQuery, state: FSMContext):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    _, field, raw = cb.data.split(":")
    if field == "phone":
        await _ask(cb, state, Ask.phone, "yangi telefon raqamini yozing.", uid=int(raw))
    else:
        await _ask(cb, state, Ask.car, "mashina markasi va raqamini yozing.", uid=int(raw))


@router.message(Ask.phone, F.text, _msg_allowed, _is_answer)
async def phone_received(message: Message, state: FSMContext):
    phone = texts.parse_phone(message.text)
    if not phone:
        await message.reply("Raqam noto'g'ri. Savolga qayta reply qiling, masalan: 90 123 45 67")
        return
    await _save_field(message, state, "phone", phone)


@router.message(Ask.car, F.text, _msg_allowed, _is_answer)
async def car_received(message: Message, state: FSMContext):
    await _save_field(message, state, "car", message.text.strip()[:60])


async def _save_field(message: Message, state: FSMContext, field: str, value: str) -> None:
    uid = (await state.get_data())["uid"]
    await state.clear()
    await db.update_user_field(uid, field, value)
    card = await _card(uid)
    if card:
        await message.answer(card[0], reply_markup=card[1])


# ---------- yozishma ----------
@router.callback_query(F.data.startswith("p:write:"))
async def write(cb: CallbackQuery, state: FSMContext):
    if not _cb_allowed(cb):
        return await cb.answer("Ruxsat yo'q.", show_alert=True)
    uid = int(cb.data.split(":")[2])
    u = await db.get_user(uid)
    if not u or not u["started"]:
        return await cb.answer(
            "Bu odam botni ochmagan. Telegram botga birinchi bo'lib yozishga ruxsat bermaydi.",
            show_alert=True,
        )
    await _ask(cb, state, Ask.message, f"<b>{e(u['name'])}</b> ga xabaringizni yozing.", uid=uid)


@router.message(Ask.message, _msg_allowed, _is_answer)
async def write_received(message: Message, state: FSMContext, bot: Bot):
    uid = (await state.get_data())["uid"]
    await state.clear()
    try:
        if message.text:
            await bot.send_message(uid, f"💬 <b>Admin:</b>\n{e(message.text)}")
        else:
            await message.copy_to(uid)
    except (TelegramForbiddenError, TelegramBadRequest):
        log.warning("Xabar yetmadi: %s", uid)
        await message.reply("⚠️ Xabar yetmadi: u botni to'xtatgan bo'lishi mumkin.")
        return
    await message.reply(
        "✅ Yuborildi. Javobi admin guruhiga keladi.",
        reply_markup=_kb([_btn("✍️ Yana yozish", f"p:write:{uid}"), *BACK]),
    )
