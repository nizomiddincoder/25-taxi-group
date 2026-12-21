"""Admin imkoniyatlari: /admin paneli, shofyor biriktirish, bloklash, mijozga javob berish."""
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message, ReactionTypeEmoji

import config
import db
import kb
import texts
from handlers.admin import _is_admin
from texts import e

log = logging.getLogger(__name__)

router = Router()

ORDER_STATUS = {
    "new": "🆕 yangi",
    "taken": "🙋 qabul qilingan",
    "assigned": "🚖 shofyor biriktirilgan",
    "done": "✅ bajarilgan",
    "cancelled": "❌ bekor qilingan",
}


def _msg_is_admin(message: Message) -> bool:
    if message.chat.id != config.ADMIN_GROUP_ID or not message.from_user:
        return False
    return not config.ADMIN_IDS or message.from_user.id in config.ADMIN_IDS


async def _try_send(bot: Bot, chat_id: int, text: str) -> bool:
    try:
        await bot.send_message(chat_id, text)
        return True
    except Exception:
        return False


def _ok(flag: bool) -> str:
    return "✅" if flag else "⚠️ yetmadi (botni ochmagan)"


# ---------- /admin paneli ----------
@router.message(Command("admin"), F.chat.id == config.ADMIN_GROUP_ID)
async def admin_panel(message: Message):
    if not _msg_is_admin(message):
        return
    await message.answer("🛠 <b>Admin paneli</b>", reply_markup=kb.admin_panel_kb())


@router.callback_query(F.data == "adm:stats")
async def panel_stats(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    s = await db.stats()
    await cb.message.answer(
        "📊 <b>Statistika</b>\n\n"
        f"📢 E'lonlar: bugun <b>{s['trips_today']}</b>, faol <b>{s['trips_active']}</b>, "
        f"tasdiq kutayotgan <b>{s['trips_pending']}</b>\n"
        f"📨 Buyurtmalar: bugun <b>{s['orders_today']}</b>, ochiq <b>{s['orders_open']}</b>, "
        f"bajarilgan <b>{s['orders_done']}</b>\n"
        f"🚖 Shofyorlar: <b>{s['drivers']}</b>\n"
        f"🚫 Bloklanganlar: <b>{s['blocked']}</b>"
    )
    await cb.answer()


@router.callback_query(F.data == "adm:orders")
async def panel_orders(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    orders = await db.open_orders()
    if not orders:
        await cb.message.answer("📋 Ochiq buyurtmalar yo'q.")
        await cb.answer()
        return
    lines = ["📋 <b>Ochiq buyurtmalar</b>\n"]
    for o in orders:
        c = await db.get_user(o["client_id"])
        lines.append(
            f"#{o['id']} {e(o['from_place'])} → {e(o['to_place'])}, {e(o['depart'])}, "
            f"{o['people']} kishi\n   👤 {e(c['name'] if c else '?')} {texts.phones(c) if c else ''} "
            f"— {ORDER_STATUS.get(o['status'], o['status'])}"
        )
    await cb.message.answer("\n".join(lines)[:4000])
    await cb.answer()


@router.callback_query(F.data == "adm:drivers")
async def panel_drivers(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    drivers = await db.list_drivers()
    if not drivers:
        await cb.message.answer("🚖 Hali ro'yxatdan o'tgan shofyor yo'q.")
        await cb.answer()
        return
    lines = ["🚖 <b>Shofyorlar</b> (bloklash uchun tugmani bosing)\n"]
    for d in drivers:
        lines.append(f"👤 {e(d['name'])} — {texts.phones(d)} — {e(d['car'])}")
    await cb.message.answer("\n".join(lines)[:4000], reply_markup=kb.drivers_block_kb(drivers))
    await cb.answer()


async def _blocked_view() -> tuple[str, InlineKeyboardMarkup | None]:
    blocked = await db.list_blocked()
    if not blocked:
        return "🚫 Bloklanganlar yo'q.", None
    return "🚫 <b>Bloklanganlar</b> (chiqarish uchun tugmani bosing)", kb.blocked_kb(blocked)


@router.callback_query(F.data == "adm:blocked")
async def panel_blocked(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    text, markup = await _blocked_view()
    await cb.message.answer(text, reply_markup=markup)
    await cb.answer()


# ---------- bloklash / blokdan chiqarish ----------
@router.callback_query(F.data.startswith("blk:"))
async def block(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    uid = int(cb.data.split(":")[1])
    if uid in config.ADMIN_IDS:
        await cb.answer("Adminni bloklab bo'lmaydi.", show_alert=True)
        return
    u = await db.get_user(uid)
    name = (u["name"] if u and u["name"] else None) or str(uid)
    await db.block_user(uid, name)
    closed = await db.close_driver_trips(uid) if u and u["is_driver"] else []
    for trip_id in closed:
        await texts.delete_group_posts(bot, trip_id)
    note = f", {len(closed)} ta e'lon yopildi" if closed else ""
    await cb.answer(f"🚫 {name} bloklandi{note}", show_alert=True)

    # shu tugmani olib tashlaymiz; boshqa tugmalar bo'lmasa, "Blokdan chiqarish" qo'yamiz
    rows = cb.message.reply_markup.inline_keyboard if cb.message.reply_markup else []
    rest = [r for r in rows if not any(b.callback_data == f"blk:{uid}" for b in r)]
    try:
        await cb.message.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rest) if rest else kb.unblock_kb(uid)
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("unblk:"))
async def unblock(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    parts = cb.data.split(":")
    uid, from_list = int(parts[1]), len(parts) > 2
    await db.unblock_user(uid)
    await cb.answer("✅ Blokdan chiqarildi")
    try:
        if from_list:
            text, markup = await _blocked_view()
            await cb.message.edit_text(text, reply_markup=markup)
        else:
            await cb.message.edit_reply_markup(reply_markup=kb.admin_client_kb(uid))
    except Exception:
        pass


# ---------- buyurtmaga shofyor biriktirish ----------
@router.callback_query(F.data.startswith("ord_assign:"))
async def assign_pick(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    order_id = int(cb.data.split(":")[1])
    o = await db.get_order(order_id)
    if not o or o["trip_id"] or o["status"] not in ("new", "taken"):
        await cb.answer("Bu buyurtmaga shofyor biriktirib bo'lmaydi.", show_alert=True)
        return
    drivers = await db.list_drivers()
    if not drivers:
        await cb.answer("Ro'yxatdan o'tgan shofyor yo'q.", show_alert=True)
        return
    await cb.message.edit_reply_markup(reply_markup=kb.drivers_pick_kb(order_id, drivers))
    await cb.answer("Shofyorni tanlang")


@router.callback_query(F.data.startswith("ord_back:"))
async def assign_back(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    order_id = int(cb.data.split(":")[1])
    o = await db.get_order(order_id)
    markup = (
        kb.admin_order_next_kb(order_id, with_assign=True)
        if o["status"] == "taken"
        else kb.admin_order_kb(order_id, o["client_id"], with_assign=True)
    )
    await cb.message.edit_reply_markup(reply_markup=markup)
    await cb.answer()


@router.callback_query(F.data.startswith("ord_set:"))
async def assign_set(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    _, oid, did = cb.data.split(":")
    order_id, driver_id = int(oid), int(did)
    if not await db.assign_order(order_id, driver_id):
        await cb.answer("Buyurtma allaqachon biriktirilgan yoki yopilgan.", show_alert=True)
        return
    o = await db.get_order(order_id)
    driver = await db.get_user(driver_id)
    client = await db.get_user(o["client_id"])

    to_driver = await _try_send(
        bot,
        driver_id,
        f"🆕 <b>SIZGA BUYURTMA BIRIKTIRILDI</b> (#{order_id})\n{texts.LINE}\n"
        f"📍 {texts.bold_both(o['from_place'] + ' → ' + o['to_place'])}\n"
        f"🕒 {texts.bold_both(o['depart'])}\n"
        f"👥 <b>{o['people']} kishi</b>\n{texts.LINE}\n"
        f"👤 {texts.user_link(client['tg_id'], client['name'], client['username'])}\n"
        f"📞 <b>{texts.phones(client)}</b>",
    )
    to_client = await _try_send(
        bot,
        client["tg_id"],
        f"🚖 <b>Buyurtmangizga shofyor biriktirildi</b>\n"
        f"👤 {e(driver['name'])}\n🚘 {e(driver['car'])}\n📞 {texts.phones(driver)}",
    )
    await cb.message.edit_text(
        cb.message.html_text
        + f"\n\n🚖 <b>Biriktirildi:</b> {texts.user_link(driver['tg_id'], driver['name'], driver['username'])}, "
        f"{texts.phones(driver)}\n(shofyorga: {_ok(to_driver)}, mijozga: {_ok(to_client)})",
        reply_markup=kb.admin_order_next_kb(order_id, with_assign=False),
    )
    await cb.answer("Biriktirildi")


# ---------- buyurtma yakuni ----------
@router.callback_query(F.data.startswith("ord_done:"))
async def order_done(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    order_id = int(cb.data.split(":")[1])
    if not await db.set_order_status(order_id, "done", ("new", "taken", "assigned")):
        await cb.answer("Buyurtma allaqachon yopilgan.", show_alert=True)
        return
    await cb.message.edit_text(
        cb.message.html_text + f"\n\n✅ <b>Bajarildi</b> ({e(cb.from_user.full_name)})",
        reply_markup=None,
    )
    await cb.answer("Bajarildi")


@router.callback_query(F.data.startswith("ord_cancel:"))
async def order_cancel(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    order_id = int(cb.data.split(":")[1])
    if not await db.set_order_status(order_id, "cancelled", ("new", "taken", "assigned")):
        await cb.answer("Buyurtma allaqachon yopilgan.", show_alert=True)
        return
    o = await db.get_order(order_id)
    driver_id = o["driver_id"]
    if o["trip_id"]:  # e'londan buyurtma: o'rinlarni qaytaramiz
        await db.release_seats(o["trip_id"], o["people"])
        await texts.refresh_group_post(bot, o["trip_id"])
        trip = await db.get_trip(o["trip_id"])
        driver_id = trip["driver_id"] if trip else None
    if driver_id:
        await _try_send(
            bot,
            driver_id,
            f"❌ Buyurtma #{order_id} bekor qilindi:\n"
            f"{e(o['from_place'])} → {e(o['to_place'])}, {e(o['depart'])}",
        )
    await cb.message.edit_text(
        cb.message.html_text + f"\n\n❌ <b>Bekor qilindi</b> ({e(cb.from_user.full_name)})",
        reply_markup=None,
    )
    await cb.answer("Bekor qilindi")


# ---------- mijozga javob: admin xabariga reply ----------
@router.message(F.chat.id == config.ADMIN_GROUP_ID, F.reply_to_message)
async def reply_to_client(message: Message, bot: Bot):
    if not message.from_user or message.from_user.is_bot:
        return
    if config.ADMIN_IDS and message.from_user.id not in config.ADMIN_IDS:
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
        log.exception("Mijozga javob yuborilmadi")
        await message.reply("⚠️ Xabarni yuborib bo'lmadi.")
        return
    try:
        await message.react([ReactionTypeEmoji(emoji="👍")])
    except Exception:
        await message.reply("✅ Mijozga yuborildi")
