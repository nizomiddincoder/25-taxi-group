"""Profilim: ism, telefon, qo'shimcha telefon, mashina (shofyor) va til (lotin/kirill)."""
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import db
import kb
import texts
from handlers import driver
from states import Profile
from texts import e

router = Router()
router.message.filter(F.chat.type == "private")

LANG_NAME = {"lat": "Lotin", "cyr": "Кирилл"}


async def show_profile(target: Message, user_id: int) -> None:
    u = await db.get_user(user_id)
    lang = await db.get_lang(user_id)
    if not u or not u["name"]:
        text = (
            "👤 <b>Profilim</b>\n\n"
            "Siz hali ro'yxatdan o'tmagansiz. Birinchi buyurtma yoki e'londa ism va telefon "
            "so'raladi, keyin qayta so'ralmaydi.\n"
            f"🌐 Til: <b>{LANG_NAME[lang]}</b>"
        )
        await target.answer(text, reply_markup=kb.profile_kb(False, False))
        return
    lines = [
        "👤 <b>Profilim</b>\n",
        f"✏️ Ism: <b>{e(u['name'])}</b>",
        f"📞 Telefon: <b>{e(u['phone'])}</b>",
        f"➕ Qo'shimcha: <b>{e(u['phone2']) if u['phone2'] else '—'}</b>",
    ]
    if u["is_driver"]:
        lines.append(f"🚘 Mashina: <b>{e(u['car'])}</b>")
    lines.append(f"🌐 Til: <b>{LANG_NAME[lang]}</b>")
    await target.answer(
        "\n".join(lines), reply_markup=kb.profile_kb(bool(u["is_driver"]), True)
    )


@router.callback_query(F.data.startswith("pf:"))
async def profile_action(cb: CallbackQuery, state: FSMContext):
    if not cb.message or cb.message.chat.type != "private":
        await cb.answer()
        return
    parts = cb.data.split(":")
    action = parts[1]
    uid = cb.from_user.id

    if action == "lang":
        await db.set_lang(uid, parts[2])
        await cb.answer("✅")
        await cb.message.answer("✅ Til o'zgartirildi.", reply_markup=kb.main_menu())
        await show_profile(cb.message, uid)
        return

    u = await db.get_user(uid)
    if not u:
        await cb.answer("Avval ro'yxatdan o'ting.", show_alert=True)
        return

    # ---- rolni o'zgartirish ----
    if action == "role":
        if u["is_driver"]:
            await cb.message.answer(
                "🙋 <b>Mijoz bo'lasizmi?</b>\n\nFaol e'lonlaringiz yopiladi va guruhlardan "
                "o'chiriladi. Keyin yana shofyor bo'lish mumkin.",
                reply_markup=kb.role_confirm_kb(),
            )
        else:
            await state.clear()
            await driver.begin_trip(cb.message, state, user_id=uid, from_profile=True)
        await cb.answer()
        return
    if action == "role_no":
        await cb.message.edit_text("↩️ Bekor qilindi.")
        await cb.answer()
        return
    if action == "role_yes":
        if u["is_driver"]:
            closed = await db.close_driver_trips(uid)
            for trip_id in closed:
                await texts.delete_group_posts(cb.bot, trip_id)
            await db.set_is_driver(uid, False)
        await state.clear()
        await cb.message.edit_text("✅ Endi siz <b>mijoz</b>siz.")
        await cb.message.answer("Asosiy menyu 👇", reply_markup=kb.main_menu())
        await show_profile(cb.message, uid)
        await cb.answer()
        return

    prompts = {
        "name": (Profile.name, "✏️ Yangi ismingizni yozing:", kb.cancel_kb()),
        "phone": (Profile.phone, "📞 Yangi telefon raqamingizni yozing yoki tugma bilan yuboring:", kb.phone_kb()),
        "phone2": (
            Profile.phone2,
            "➕ Qo'shimcha telefon raqamni yozing:",
            kb.phone2_kb(allow_remove=bool(u["phone2"])),
        ),
        "car": (Profile.car, "🚘 Mashina markasi va raqamini yozing:", kb.cancel_kb()),
    }
    if action not in prompts or (action == "car" and not u["is_driver"]):
        await cb.answer()
        return
    st, text, markup = prompts[action]
    await state.set_state(st)
    await cb.message.answer(text, reply_markup=markup)
    await cb.answer()


async def _saved(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("✅ Saqlandi.", reply_markup=kb.main_menu())
    await show_profile(message, message.from_user.id)


@router.message(Profile.name, F.text)
async def set_name(message: Message, state: FSMContext):
    name = message.text.strip()[:60]
    if len(name) < 2:
        await message.answer("Ismni to'liqroq yozing.")
        return
    await db.update_user_field(message.from_user.id, "name", name)
    await _saved(message, state)


def _phone_from(message: Message) -> str | None:
    if message.contact:
        return texts.parse_phone(message.contact.phone_number)
    return texts.parse_phone(message.text or "")


@router.message(Profile.phone)
async def set_phone(message: Message, state: FSMContext):
    phone = _phone_from(message)
    if not phone:
        await message.answer("Raqam noto'g'ri. Masalan: 90 123 45 67 yoki +998 90 123 45 67")
        return
    await db.update_user_field(message.from_user.id, "phone", phone)
    await _saved(message, state)


@router.message(Profile.phone2)
async def set_phone2(message: Message, state: FSMContext):
    if kb.is_btn(message.text, kb.BTN_REMOVE):
        await db.update_user_field(message.from_user.id, "phone2", None)
        await _saved(message, state)
        return
    phone = _phone_from(message)
    if not phone:
        await message.answer("Raqam noto'g'ri. Masalan: 90 123 45 67 yoki +998 90 123 45 67")
        return
    await db.update_user_field(message.from_user.id, "phone2", phone)
    await _saved(message, state)


@router.message(Profile.car, F.text)
async def set_car(message: Message, state: FSMContext):
    await db.update_user_field(message.from_user.id, "car", message.text.strip()[:60])
    await _saved(message, state)
