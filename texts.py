import html
import logging
import re

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest

import config
import db
import kb
import translit

log = logging.getLogger(__name__)

STATUS_LABEL = {
    "pending": "⏳ Admin tasdig'i kutilmoqda",
    "approved": "🟢 Faol",
    "rejected": "❌ Rad etildi",
    "full": "✅ To'ldi",
    "closed": "🔒 Yopilgan",
}


def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=False)


def parse_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        digits = "998" + digits
    if 7 <= len(digits) <= 15:  # istalgan telefon raqam (boshqa davlat ham)
        return "+" + digits
    return None


def user_link(tg_id: int, name: str, username: str | None = None) -> str:
    s = f'<a href="tg://user?id={tg_id}">{e(name)}</a>'
    if username:
        s += f" (@{e(username)})"
    return s


def phones(u) -> str:
    """Asosiy va qo'shimcha telefon (HTML-xavfsiz): '+998.. | +998..'"""
    parts = [u["phone"]] if u["phone"] else []
    if "phone2" in u.keys() and u["phone2"]:
        parts.append(u["phone2"])
    return " | ".join(e(x) for x in parts)


def trip_text(t, driver, with_id: bool = False) -> str:
    head = f"🚖 <b>{e(t['from_place'])} → {e(t['to_place'])}</b>"
    if with_id:
        head += f"  <i>#{t['id']}</i>"
    lines = [
        head,
        f"🕒 Vaqt: <b>{e(t['depart'])}</b>",
        f"👥 Bo'sh o'rin: <b>{t['seats_left']}</b> / {t['seats_total']}",
    ]
    if driver:
        if driver["car"]:
            lines.append(f"🚘 Mashina: {e(driver['car'])}")
        lines.append(f"👤 Shofyor: {e(driver['name'])}")
        lines.append(f"📞 Telefon: {phones(driver)}")
    if t["note"]:
        lines.append(f"💬 {e(t['note'])}")
    if t["status"] != "approved":
        lines.append(f"\n<b>{STATUS_LABEL.get(t['status'], t['status'])}</b>")
    return "\n".join(lines)


async def publish_trip(bot: Bot, trip_id: int) -> int:
    """E'lonni barcha asosiy guruhlarga chiqaradi. Nechta guruhga yetganini qaytaradi."""
    t = await db.get_trip(trip_id)
    driver = await db.get_user(t["driver_id"])
    sent = 0
    for chat_id in config.MAIN_GROUP_IDS:
        try:
            msg = await bot.send_message(
                chat_id, trip_text(t, driver), reply_markup=kb.trip_post_kb(trip_id)
            )
            await db.add_trip_post(trip_id, chat_id, msg.message_id)
            sent += 1
        except Exception:
            log.exception("E'lon guruhga chiqmadi: %s (bot u yerda adminmi?)", chat_id)
    return sent


async def refresh_group_post(bot: Bot, trip_id: int) -> None:
    """Barcha guruhlardagi e'lonni (o'rin soni / holat) yangilaydi."""
    t = await db.get_trip(trip_id)
    if not t:
        return
    driver = await db.get_user(t["driver_id"])
    markup = kb.trip_post_kb(trip_id) if t["status"] == "approved" else None
    for p in await db.trip_posts(trip_id):
        try:
            await bot.edit_message_text(
                trip_text(t, driver),
                chat_id=p["chat_id"],
                message_id=p["message_id"],
                reply_markup=markup,
            )
        except TelegramBadRequest as ex:
            if "not modified" not in str(ex):
                log.warning("E'lonni yangilab bo'lmadi: %s", ex)


async def delete_group_posts(bot: Bot, trip_id: int) -> None:
    """E'lonni barcha guruhlardan o'chiradi (bo'lmasa 'Yopilgan' deb belgilaydi)."""
    for p in await db.trip_posts(trip_id):
        try:
            await bot.delete_message(p["chat_id"], p["message_id"])
        except Exception:
            await refresh_group_post(bot, trip_id)
            return


LINE = "━━━━━━━━━━━━━━━"


def bold_both(text: str, indent: str = "      ") -> str:
    """Matnni qalin qilib, avval lotin, keyin kirill harfida beradi (bir xil bo'lsa bir marta)."""
    lat, cyr = translit.both(text)
    if lat.strip() == cyr.strip():
        return f"<b>{e(lat)}</b>"
    return f"<b>{e(lat)}</b>\n{indent}<b>{e(cyr)}</b>"


async def notify_admin_order(bot: Bot, order_id: int) -> None:
    o = await db.get_order(order_id)
    client = await db.get_user(o["client_id"])
    trip = await db.get_trip(o["trip_id"]) if o["trip_id"] else None
    route = f"{o['from_place']} → {o['to_place']}"
    lines = [
        f"🆕 <b>YANGI BUYURTMA #{o['id']}</b>",
        LINE,
        f"📍 {bold_both(route)}",
        f"🕒 {bold_both(o['depart'])}",
        f"👥 <b>{o['people']} kishi</b>",
        LINE,
        f"👤 <b>Mijoz:</b> {user_link(client['tg_id'], client['name'], client['username'])}",
        f"📞 <b>{phones(client)}</b>",
        "📌 <b>E'londan buyurtma</b>" if trip else "📌 <b>Mustaqil buyurtma</b>",
    ]
    if trip:
        d = await db.get_user(trip["driver_id"])
        lines.append(
            f"🚖 <b>Shofyor (e'lon #{trip['id']}):</b> "
            f"{user_link(d['tg_id'], d['name'], d['username'])}, <b>{phones(d)}</b>"
        )
    lines.append("\n↩️ <i>Mijozga javob yozish uchun shu xabarga reply qiling.</i>")
    await send_admin(
        bot,
        "\n".join(lines),
        client["tg_id"],
        kb.admin_order_kb(order_id, client["tg_id"], with_assign=trip is None),
    )

async def send_admin(bot: Bot, text: str, client_id: int, markup=None):
    """Admin guruhiga yuboradi va xabarni mijozga bog'laydi (reply bilan javob berish uchun)."""
    msg = await bot.send_message(config.ADMIN_GROUP_ID, text, reply_markup=markup)
    await db.link_msg(msg.message_id, client_id)
    return msg
