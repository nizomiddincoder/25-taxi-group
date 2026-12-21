"""/start, asosiy menyu va bekor qilish. Eng birinchi ulanadi, shuning uchun
menyu tugmalari istalgan holatda (state) ishlaydi."""
from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import kb
from handlers import client, driver

router = Router()
router.message.filter(F.chat.type == "private")

WELCOME = (
    "Assalomu alaykum! 🚖\n\n"
    "• Yo'lovchi bo'lsangiz: guruhdagi e'londan <b>Buyurtma berish</b> ni bosing "
    "yoki guruhga yozing, xabaringiz adminga yetkaziladi.\n"
    "• Shofyor bo'lsangiz: <b>E'lon berish</b> orqali qatnov e'loningizni yuboring."
)


@router.message(CommandStart(deep_link=True))
async def start_deeplink(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    args = command.args or ""
    if args.startswith("o_") and args[2:].isdigit():
        await client.begin_trip_order(message, state, int(args[2:]))
        return
    if args == "order":
        await client.begin_order(message, state)
        return
    if args == "trip":
        await driver.begin_trip(message, state)
        return
    await message.answer(WELCOME, reply_markup=kb.main_menu())


@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(WELCOME, reply_markup=kb.main_menu())


@router.message(Command("cancel"))
@router.message(F.text == kb.BTN_CANCEL)
async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Bekor qilindi.", reply_markup=kb.main_menu())


@router.message(F.text == kb.BTN_ORDER)
async def menu_order(message: Message, state: FSMContext):
    await state.clear()
    await client.begin_order(message, state)


@router.message(F.text == kb.BTN_TRIP)
async def menu_trip(message: Message, state: FSMContext):
    await state.clear()
    await driver.begin_trip(message, state)


@router.message(F.text == kb.BTN_MY)
async def menu_my(message: Message, state: FSMContext):
    await state.clear()
    await driver.my_trips(message)
