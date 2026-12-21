"""/start, til tanlash, asosiy menyu va bekor qilish. Eng birinchi ulanadi, shuning uchun
menyu tugmalari istalgan holatda (state) ishlaydi."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import db
import kb
from handlers import client, driver, profile
from states import LangChoose

router = Router()
router.message.filter(F.chat.type == "private")

WELCOME = (
    "Assalomu alaykum! 🚖\n\n"
    "• Yo'lovchi bo'lsangiz: guruhdagi e'londan <b>Buyurtma berish</b> ni bosing "
    "yoki guruhga yozing, xabaringiz adminga yetkaziladi.\n"
    "• Shofyor bo'lsangiz: <b>E'lon berish</b> orqali qatnov e'loningizni yuboring."
)


async def _route_start(message: Message, state: FSMContext, args: str) -> None:
    if args.startswith("o_") and args[2:].isdigit():
        await client.begin_trip_order(message, state, int(args[2:]))
    elif args == "order":
        await client.begin_order(message, state)
    elif args == "trip":
        await driver.begin_trip(message, state)
    else:
        await message.answer(WELCOME, reply_markup=kb.main_menu())


async def _start(message: Message, state: FSMContext, args: str) -> None:
    await state.clear()
    # birinchi marta: lotin yoki kirill tanlaydi (keyin qayta so'ralmaydi)
    if await db.get_lang_opt(message.from_user.id) is None:
        await state.set_state(LangChoose.choose)
        await state.update_data(pending=args)
        await message.answer(
            "🌐 <b>Tilni tanlang / Тилни танланг:</b>", reply_markup=kb.lang_kb()
        )
        return
    await _route_start(message, state, args)


@router.message(CommandStart(deep_link=True))
async def start_deeplink(message: Message, command: CommandObject, state: FSMContext):
    await _start(message, state, command.args or "")


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await _start(message, state, "")


@router.message(LangChoose.choose, F.text.in_([kb.BTN_LAT, kb.BTN_CYR]))
async def lang_chosen(message: Message, state: FSMContext):
    await db.set_lang(message.from_user.id, "lat" if message.text == kb.BTN_LAT else "cyr")
    pending = (await state.get_data()).get("pending", "")
    await state.clear()
    await message.answer("✅ Til tanlandi. Keyin Profilim bo'limidan o'zgartirish mumkin.")
    await _route_start(message, state, pending)


@router.message(LangChoose.choose)
async def lang_retry(message: Message):
    await message.answer(
        "🌐 Tilni tugma orqali tanlang / Тилни тугма орқали танланг 👇", reply_markup=kb.lang_kb()
    )


@router.message(Command("cancel"))
@router.message(F.text.in_(kb.variants(kb.BTN_CANCEL)))
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=kb.main_menu())


@router.message(F.text.in_(kb.variants(kb.BTN_ORDER)))
async def menu_order(message: Message, state: FSMContext):
    await state.clear()
    await client.begin_order(message, state)


@router.message(F.text.in_(kb.variants(kb.BTN_TRIP)))
async def menu_trip(message: Message, state: FSMContext):
    await state.clear()
    await driver.begin_trip(message, state)


@router.message(F.text.in_(kb.variants(kb.BTN_MY)))
async def menu_my(message: Message, state: FSMContext):
    await state.clear()
    await driver.my_trips(message)


@router.message(F.text.in_(kb.variants(kb.BTN_PROFILE)))
async def menu_profile(message: Message, state: FSMContext):
    await state.clear()
    await profile.show_profile(message, message.from_user.id)
