import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import db
import kb
import texts
from states import ClientReg, OrderForm, TripOrder
from texts import e

log = logging.getLogger(__name__)

router = Router()
router.message.filter(F.chat.type == "private")


# ---------- kirish nuqtalari ----------
async def begin_trip_order(message: Message, state: FSMContext, trip_id: int) -> None:
    """Guruhdagi e'londan 'Buyurtma berish' bosilganda."""
    trip = await db.get_trip(trip_id)
    if not trip or trip["status"] != "approved":
        await message.answer(
            "😔 Bu e'lon yopilgan yoki o'rinlar tugagan.", reply_markup=kb.main_menu()
        )
        return
    await state.update_data(trip_id=trip_id)
    await message.answer(
        f"🚖 <b>{e(trip['from_place'])} → {e(trip['to_place'])}</b>, {e(trip['depart'])}"
    )
    await _ask_contact(message, state)


async def begin_order(message: Message, state: FSMContext) -> None:
    """Mustaqil buyurtma (guruhdagi tugma yoki menyu orqali)."""
    await state.update_data(trip_id=None)
    await _ask_contact(message, state)


# ---------- ism va telefon ----------
async def _ask_contact(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if user and user["name"] and user["phone"]:
        # avval ro'yxatdan o'tgan: ism va telefonni qayta so'ramaymiz
        await _continue(message, state)
        return
    if not user or not user["name"]:
        await state.set_state(ClientReg.name)
        await message.answer(
            "👤 Ismingizni yozing yoki tugmani bosing:",
            reply_markup=kb.name_kb(message.from_user.full_name),
        )
        return
    await _ask_phone(message, state, None)


async def _continue(message: Message, state: FSMContext) -> None:
    """Ism/telefon tayyor bo'lgach: e'londan buyurtma yoki mustaqil buyurtma qadamiga o'tish."""
    data = await state.get_data()
    trip_id = data.get("trip_id")
    if trip_id:
        trip = await db.get_trip(trip_id)
        if not trip or trip["status"] != "approved":
            await state.clear()
            await message.answer(
                "😔 Bu e'lon yopilgan yoki o'rinlar tugagan.", reply_markup=kb.main_menu()
            )
            return
        await state.set_state(TripOrder.people)
        await message.answer(
            f"👥 Necha kishi borasiz? (bo'sh o'rin: {trip['seats_left']})",
            reply_markup=kb.people_kb(trip["seats_left"]),
        )
    else:
        await state.set_state(OrderForm.from_place)
        await message.answer("📍 Qayerdan ketasiz?", reply_markup=kb.cancel_kb())


async def _ask_phone(message: Message, state: FSMContext, saved: str | None) -> None:
    await state.set_state(ClientReg.phone)
    await message.answer(
        "📞 Aloqa uchun telefon raqamini yozing (istalgan raqam bo'lishi mumkin) "
        "yoki tugma orqali yuboring:",
        reply_markup=kb.phone_kb(saved),
    )


@router.message(ClientReg.name, F.text)
async def reg_name(message: Message, state: FSMContext):
    name = message.text.strip()[:60]
    if len(name) < 2:
        await message.answer("Ismingizni to'liqroq yozing.")
        return
    await state.update_data(name=name)
    user = await db.get_user(message.from_user.id)
    await _ask_phone(message, state, user["phone"] if user else None)


@router.message(ClientReg.phone)
async def reg_phone(message: Message, state: FSMContext):
    if message.contact:
        phone = texts.parse_phone(message.contact.phone_number)
    else:
        phone = texts.parse_phone(message.text or "")
    if not phone:
        await message.answer("Raqam noto'g'ri. Masalan: 90 123 45 67 yoki +998 90 123 45 67")
        return
    data = await state.get_data()
    user = await db.get_user(message.from_user.id)
    u = message.from_user
    name = data.get("name") or (user["name"] if user else None) or u.full_name
    await db.save_client(u.id, u.username, name, phone)

    await state.set_state(ClientReg.phone2)
    await message.answer(
        "➕ Qo'shimcha telefon raqamingiz bormi? (ixtiyoriy)\n"
        "Yozing yoki o'tkazib yuboring. Keyinroq Profilim bo'limidan ham qo'shish mumkin.",
        reply_markup=kb.phone2_kb(),
    )


@router.message(ClientReg.phone2)
async def reg_phone2(message: Message, state: FSMContext):
    if not kb.is_btn(message.text, kb.BTN_SKIP):
        phone2 = texts.parse_phone(
            message.contact.phone_number if message.contact else (message.text or "")
        )
        if not phone2:
            await message.answer("Raqam noto'g'ri. Masalan: 90 123 45 67 yoki o'tkazib yuboring.")
            return
        await db.update_user_field(message.from_user.id, "phone2", phone2)
    await _continue(message, state)


# ---------- e'londan buyurtma ----------
@router.message(TripOrder.people, F.text)
async def trip_people(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    trip_id = data["trip_id"]
    t = message.text.strip()
    if not t.isdigit() or int(t) < 1:
        await message.answer("Odam sonini raqam bilan yozing (masalan: 2).")
        return
    n = int(t)
    if not await db.reserve_seats(trip_id, n):
        trip = await db.get_trip(trip_id)
        if trip and trip["status"] == "approved":
            await message.answer(f"Bo'sh o'rin yetarli emas (qolgan: {trip['seats_left']}).")
            return
        await state.clear()
        await message.answer("😔 O'rinlar tugadi yoki e'lon yopildi.", reply_markup=kb.main_menu())
        await texts.refresh_group_post(bot, trip_id)
        return
    await state.clear()
    trip = await db.get_trip(trip_id)
    order_id = await db.create_order(
        message.from_user.id, trip_id, trip["from_place"], trip["to_place"], trip["depart"], n
    )
    await message.answer(
        f"✅ Buyurtmangiz qabul qilindi!\n\n"
        f"📍 {e(trip['from_place'])} → {e(trip['to_place'])}\n"
        f"🕒 {e(trip['depart'])}\n👥 {n} kishi\n\n"
        f"Tez orada siz bilan bog'lanishadi.",
        reply_markup=kb.main_menu(),
    )
    await texts.refresh_group_post(bot, trip_id)
    try:
        await texts.notify_admin_order(bot, order_id)
    except Exception:
        log.exception("Admin guruhiga buyurtma yuborilmadi")
    client = await db.get_user(message.from_user.id)
    try:
        await bot.send_message(
            trip["driver_id"],
            f"🆕 <b>E'loningizga buyurtma!</b> (#{trip_id})\n"
            f"📍 {e(trip['from_place'])} → {e(trip['to_place'])}, {e(trip['depart'])}\n"
            f"👤 {texts.user_link(client['tg_id'], client['name'], client['username'])}\n"
            f"📞 {texts.phones(client)}\n👥 {n} kishi\n"
            f"Qolgan o'rin: {trip['seats_left']}",
        )
    except Exception:
        log.warning("Shofyorga xabar yuborilmadi (u botni ochmagan bo'lishi mumkin)")


# ---------- mustaqil buyurtma ----------
@router.message(OrderForm.from_place, F.text)
async def order_from(message: Message, state: FSMContext):
    await state.update_data(from_place=message.text.strip()[:60])
    await state.set_state(OrderForm.to_place)
    await message.answer("📍 Qayerga borasiz?")


@router.message(OrderForm.to_place, F.text)
async def order_to(message: Message, state: FSMContext):
    await state.update_data(to_place=message.text.strip()[:60])
    await state.set_state(OrderForm.depart)
    await message.answer("🕒 Qachon ketmoqchisiz? (masalan: bugun 18:00)")


@router.message(OrderForm.depart, F.text)
async def order_depart(message: Message, state: FSMContext):
    await state.update_data(depart=message.text.strip()[:40])
    await state.set_state(OrderForm.people)
    await message.answer("👥 Necha kishi?", reply_markup=kb.people_kb())


@router.message(OrderForm.people, F.text)
async def order_people(message: Message, state: FSMContext, bot: Bot):
    t = message.text.strip()
    if not t.isdigit() or not 1 <= int(t) <= 20:
        await message.answer("Odam sonini raqam bilan yozing (masalan: 2).")
        return
    d = await state.get_data()
    await state.clear()
    order_id = await db.create_order(
        message.from_user.id, None, d["from_place"], d["to_place"], d["depart"], int(t)
    )
    await message.answer(
        "✅ Buyurtmangiz adminga yuborildi. Tez orada siz bilan bog'lanishadi.",
        reply_markup=kb.main_menu(),
    )
    try:
        await texts.notify_admin_order(bot, order_id)
    except Exception:
        log.exception("Admin guruhiga buyurtma yuborilmadi")
