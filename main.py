import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import config
import db
from handlers import admin, client, driver, group, menu, panel, profile
from middlewares import BlockMiddleware, ScriptRequestMiddleware


async def check_chats(bot: Bot, bot_id: int) -> None:
    """Ishga tushganda guruhlarni tekshiradi va muammolarni logga yozadi."""
    log = logging.getLogger("check")
    targets = [("ADMIN", config.ADMIN_GROUP_ID)] + [("ASOSIY", c) for c in config.MAIN_GROUP_IDS]
    for kind, cid in targets:
        try:
            chat = await bot.get_chat(cid)
            m = await bot.get_chat_member(cid, bot_id)
        except Exception as ex:
            log.error("❌ %s guruh %s: bot ko'ra olmayapti. ID noto'g'ri yoki bot guruhda yo'q (%s)", kind, cid, ex)
            continue
        if m.status == "creator":
            log.info("✅ %s guruh '%s' (%s): bot egasi", kind, chat.title, cid)
        elif m.status != "administrator":
            log.error(
                "❌ %s guruh '%s' (%s): bot ADMIN EMAS (status=%s). Admin qiling, aks holda guruh xabarlarini ko'rmaydi",
                kind, chat.title, cid, m.status,
            )
        elif kind == "ASOSIY" and not m.can_delete_messages:
            log.error("❌ ASOSIY guruh '%s' (%s): botda 'Xabarlarni o'chirish' huquqi yo'q", chat.title, cid)
        else:
            log.info("✅ %s guruh '%s' (%s): bot admin", kind, chat.title, cid)


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    await db.init()

    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    config.BOT_USERNAME = me.username

    bot.session.middleware(ScriptRequestMiddleware())  # kirill tanlaganlarga matnni o'giradi

    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(BlockMiddleware())
    dp.callback_query.outer_middleware(BlockMiddleware())
    # tartib muhim: menu birinchi (tugmalar istalgan holatda ishlashi uchun)
    dp.include_routers(
        menu.router, driver.router, client.router, profile.router, admin.router, panel.router,
        group.router, group.unknown,
    )

    await check_chats(bot, me.id)
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Bot ishga tushdi: @%s", config.BOT_USERNAME)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
