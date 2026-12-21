import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import config
import db
import kb
import texts
from states import DriverReg, TripForm
from texts import e

log = logging.getLogger(__name__)

router = Router()
router.message.filter(F.chat.type == "private")


async def begin_trip(
    message: Message,
    state: FSMContext,
    user_id: int | None = None,
    from_profile: bool = False,
) -> None:
    """E'lon berish. Shofyor bo'lmasa: yangi bo'lsa to'liq ro'yxat; mijoz sifatida allaqachon
    ro'yxatdan o'tgan bo'lsa, ism/telefon tayyor, faqat mashina so'raladi (rolni o'zgartirish)."""
    uid = user_id or message.from_user.id
    user = await db.get_user(uid)
    if user and user["is_driver"]:
        await _ask_from(message, state)
        return
    if user and user["name"] and user["phone"]:
        await state.update_data(
            name=user["name"], phone=user["phone"], phone2=user["phone2"], from_profile=from_profile
        )
        await state.set_state(DriverReg.car)
        await message.answer(
            "🚖 <b>Shofyor bo'lish.</b> Ism va telefoningiz tayyor.\n\n"
            "🚘 Mashinangiz markasi va raqami? (masalan: Nexia 3, 01 A 123 BC)",
            reply_markup=kb.cancel_kb(),
        )
        return
    await state.set_state(DriverReg.name)
    await message.answer(
        "Shofyor sifatida ro'yxatdan o'tamiz.\n\nIsmingizni yozing:",
        reply_markup=kb.cancel_kb(),
    )


async def _ask_from(message: Message, state: FSMContext) -> None:
    await state.set_state(TripForm.from_place)
    await message.answer("📍 Qayerdan ketasiz? (masalan: Farg'ona)", reply_markup=kb.cancel_kb())


# ---------- shofyor ro'yxatdan o'tishi ----------
@router.message(DriverReg.name, F.text)
async def reg_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip()[:60])
    await state.set_state(DriverReg.phone)
    await message.answer("📞 Telefon raqamingizni yuboring:", reply_markup=kb.phone_kb())


@router.message(DriverReg.phone)
async def reg_phone(message: Message, state: FSMContext):
    if message.contact:
        if message.contact.user_id != message.from_user.id:
            await message.answer("Iltimos, o'zingizning raqamingizni yuboring.")
            return
        phone = texts.parse_phone(message.contact.phone_number) or (
            "+" + message.contact.phone_number.lstrip("+")
        )
    else:
        phone = texts.parse_phone(message.text or "")
        if not phone:
            await message.answer(
                "Raqam noto'g'ri. Tugma orqali yuboring yoki 90 123 45 67 ko'rinishida yozing."
            )
            return
    await state.update_data(phone=phone)
    await state.set_state(DriverReg.phone2)
    await message.answer(
        "➕ Qo'shimcha telefon raqamingiz bormi? (ixtiyoriy)\n"
        "Yozing yoki o'tkazib yuboring. Keyinroq Profilim bo'limidan ham qo'shish mumkin.",
        reply_markup=kb.phone2_kb(),
    )


@router.message(DriverReg.phone2)
async def reg_phone2(message: Message, state: FSMContext):
    if not kb.is_btn(message.text, kb.BTN_SKIP):
        phone2 = texts.parse_phone(
            message.contact.phone_number if message.contact else (message.text or "")
        )
        if not phone2:
            await message.answer("Raqam noto'g'ri. Masalan: 90 123 45 67 yoki o'tkazib yuboring.")
            return
        await state.update_data(phone2=phone2)
    await state.set_state(DriverReg.car)
    await message.answer(
        "🚘 Mashinangiz markasi va raqami? (masalan: Nexia 3, 01 A 123 BC)",
        reply_markup=kb.cancel_kb(),
    )


@router.message(DriverReg.car, F.text)
async def reg_car(message: Message, state: FSMContext):
    data = await state.get_data()
    u = message.from_user
    await db.save_driver(
        u.id, u.username, data["name"], data["phone"], message.text.strip()[:60], data.get("phone2")
    )
    if data.get("from_profile"):  # Profilim orqali rol o'zgartirildi
        await state.clear()
        await message.answer(
            "✅ Endi siz <b>shofyor</b>siz. E'lon berish uchun menyudagi tugmani bosing.",
            reply_markup=kb.main_menu(),
        )
        return
    await message.answer("✅ Ro'yxatdan o'tdingiz!")
    await _ask_from(message, state)


# ---------- e'lon berish ----------
@router.message(TripForm.from_place, F.text)
async def trip_from(message: Message, state: FSMContext):
    await state.update_data(from_place=message.text.strip()[:60])
    await state.set_state(TripForm.to_place)
    await message.answer("📍 Qayerga borasiz?")


@router.message(TripForm.to_place, F.text)
async def trip_to(message: Message, state: FSMContext):
    await state.update_data(to_place=message.text.strip()[:60])
    await state.set_state(TripForm.depart)
    await message.answer("🕒 Qachon ketasiz? (masalan: bugun 18:00)")


@router.message(TripForm.depart, F.text)
async def trip_depart(message: Message, state: FSMContext):
    await state.update_data(depart=message.text.strip()[:40])
    await state.set_state(TripForm.seats)
    await message.answer("👥 Nechta odam kerak? (1–8)", reply_markup=kb.people_kb())


@router.message(TripForm.seats, F.text)
async def trip_seats(message: Message, state: FSMContext):
    t = message.text.strip()
    if not t.isdigit() or not 1 <= int(t) <= 8:
        await message.answer("1 dan 8 gacha son yozing.")
        return
    await state.update_data(seats=int(t))
    await state.set_state(TripForm.note)
    await message.answer(
        "💬 Izoh qo'shasizmi? (masalan: bagaj bor, pochta olaman). Kerak bo'lmasa tugmani bosing.",
        reply_markup=kb.skip_kb(),
    )


@router.message(TripForm.note, F.text)
async def trip_note(message: Message, state: FSMContext, bot: Bot):
    note = "" if kb.is_btn(message.text, kb.BTN_SKIP) else message.text.strip()[:200]
    d = await state.get_data()
    await state.clear()
    trip_id = await db.create_trip(
        message.from_user.id, d["from_place"], d["to_place"], d["depart"], d["seats"], note
    )
    # e'lon "pending" holatda qoladi: avval admin guruhiga, tasdiqlansa guruhlarga chiqadi
    trip = await db.get_trip(trip_id)
    driver = await db.get_user(message.from_user.id)
    try:
        await bot.send_message(
            config.ADMIN_GROUP_ID,
            "📝 <b>Yangi e'lon tasdiqlash uchun</b>\n\n" + texts.trip_text(trip, driver, with_id=True),
            reply_markup=kb.admin_review_kb(trip_id),
        )
    except Exception:
        log.exception("Admin guruhiga yuborib bo'lmadi")
        await db.set_trip_status(trip_id, "closed")
        await message.answer(
            "⚠️ E'lonni adminga yuborib bo'lmadi. Keyinroq urinib ko'ring.",
            reply_markup=kb.main_menu(),
        )
        return
    await message.answer(
        "✅ E'loningiz adminga yuborildi. Tasdiqlangach guruhlarga chiqadi.",
        reply_markup=kb.main_menu(),
    )


# ---------- mening e'lonlarim ----------
async def my_trips(message: Message) -> None:
    trips = await db.driver_active_trips(message.from_user.id)
    if not trips:
        await message.answer("Faol e'lonlaringiz yo'q.", reply_markup=kb.main_menu())
        return
    driver = await db.get_user(message.from_user.id)
    for t in trips:
        await message.answer(texts.trip_text(t, driver, with_id=True), reply_markup=kb.my_trip_kb(t["id"]))


@router.callback_query(F.data.startswith("tr_close:"))
async def close_trip(cb: CallbackQuery, bot: Bot):
    trip_id = int(cb.data.split(":")[1])
    t = await db.get_trip(trip_id)
    if not t or t["driver_id"] != cb.from_user.id:
        await cb.answer("Bu sizning e'loningiz emas.", show_alert=True)
        return
    ok = await db.set_trip_status(trip_id, "closed", only_from=("pending", "approved", "full"))
    if not ok:
        await cb.answer("E'lon allaqachon yopilgan.", show_alert=True)
        return
    await texts.refresh_group_post(bot, trip_id)
    await cb.message.edit_text(cb.message.html_text + "\n\n🔒 <b>Yopildi</b>", reply_markup=None)
    await cb.answer("Yopildi")
