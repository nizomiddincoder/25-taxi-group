import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

import config
import db
import kb
import texts
from texts import e

log = logging.getLogger(__name__)

router = Router()


@router.message(Command("id"))
async def chat_id(message: Message):
    """Guruh ID sini bilish uchun (sozlash paytida)."""
    await message.answer(f"Chat ID: <code>{message.chat.id}</code>")


def _is_admin(cb: CallbackQuery) -> bool:
    if not cb.message or cb.message.chat.id != config.ADMIN_GROUP_ID:
        return False
    return not config.ADMIN_IDS or cb.from_user.id in config.ADMIN_IDS


@router.callback_query(F.data.startswith("tr_ok:"))
async def approve_trip(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    trip_id = int(cb.data.split(":")[1])
    if not await db.set_trip_status(trip_id, "approved", only_from=("pending",)):
        await cb.answer("Bu e'lon allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    sent = await texts.publish_trip(bot, trip_id)
    if sent == 0:
        await db.set_trip_status(trip_id, "pending")
        await cb.answer("Hech bir guruhga yuborib bo'lmadi. Bot guruhlarda adminmi?", show_alert=True)
        return
    trip = await db.get_trip(trip_id)
    total = len(config.MAIN_GROUP_IDS)
    await cb.message.edit_text(
        cb.message.html_text
        + f"\n\n✅ <b>Tasdiqladi:</b> {e(cb.from_user.full_name)} ({sent}/{total} guruhga chiqdi)",
        reply_markup=kb.admin_trip_kb(trip_id),  # keyin o'chirish mumkin
    )
    await cb.answer("Guruhlarga chiqarildi")
    try:
        await bot.send_message(
            trip["driver_id"],
            f"✅ E'loningiz tasdiqlandi va guruhlarga chiqarildi:\n"
            f"{e(trip['from_place'])} → {e(trip['to_place'])}, {e(trip['depart'])}",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("tr_no:"))
async def reject_trip(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    trip_id = int(cb.data.split(":")[1])
    if not await db.set_trip_status(trip_id, "rejected", only_from=("pending",)):
        await cb.answer("Bu e'lon allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    trip = await db.get_trip(trip_id)
    await cb.message.edit_text(
        cb.message.html_text + f"\n\n❌ <b>Rad etdi:</b> {e(cb.from_user.full_name)}",
        reply_markup=None,
    )
    await cb.answer("Rad etildi")
    try:
        await bot.send_message(
            trip["driver_id"],
            f"❌ E'loningiz admin tomonidan rad etildi:\n"
            f"{e(trip['from_place'])} → {e(trip['to_place'])}, {e(trip['depart'])}",
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("tr_del:"))
async def delete_trip(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    trip_id = int(cb.data.split(":")[1])
    trip = await db.get_trip(trip_id)
    if not trip or not await db.set_trip_status(trip_id, "closed", only_from=("approved", "full")):
        await cb.answer("E'lon allaqachon yopilgan.", show_alert=True)
        return
    await texts.delete_group_posts(bot, trip_id)
    await cb.message.edit_text(
        cb.message.html_text + f"\n\n🗑 <b>O'chirdi:</b> {e(cb.from_user.full_name)}",
        reply_markup=None,
    )
    await cb.answer("O'chirildi")
    try:
        await bot.send_message(
            trip["driver_id"],
            f"🗑 E'loningiz admin tomonidan guruhdan olib tashlandi:\n"
            f"{e(trip['from_place'])} → {e(trip['to_place'])}, {e(trip['depart'])}",
        )
    except Exception:
        pass

@router.callback_query(F.data.startswith("ord_take:"))
async def take_order(cb: CallbackQuery):
    if not _is_admin(cb):
        await cb.answer("Ruxsat yo'q.", show_alert=True)
        return
    order_id = int(cb.data.split(":")[1])
    if not await db.take_order(order_id, cb.from_user.full_name):
        await cb.answer("Buyurtmani allaqachon olishgan.", show_alert=True)
        return
    order = await db.get_order(order_id)
    await cb.message.edit_text(
        cb.message.html_text + f"\n\n🙋 <b>Qabul qildi:</b> {e(cb.from_user.full_name)}",
        reply_markup=kb.admin_order_next_kb(order_id, with_assign=order["trip_id"] is None),
    )
    await cb.answer("Qabul qilindi")
