import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

import config
import db
import webpanel
from handlers import autopost, groups, relay
from middlewares import BlockMiddleware


def _log_storage() -> None:
    """Railway'da baza Volume'da turganini tekshiradi (aks holda har deploy'da o'chib ketadi)."""
    import os

    log = logging.getLogger("storage")
    path = os.path.abspath(config.DB_PATH)
    vol = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "")
    on_railway = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"))
    if vol and path.startswith(os.path.abspath(vol)):
        log.info("✅ Baza Volume'da saqlanadi: %s", path)
    elif on_railway:
        log.error(
            "❌ Baza Volume'da EMAS (%s): har deploy'da barcha ma'lumot o'chadi! "
            "Volume qo'shing (mount path /data) va Variables'dan DB_PATH ni olib tashlang.",
            path,
        )
    else:
        log.info("Baza: %s", path)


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
        if kind == "ASOSIY":
            await db.add_group(cid, chat.title, True)  # panelda nomi ko'rinsin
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
    _log_storage()
    await groups.load_groups()

    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    me = await bot.get_me()
    config.BOT_USERNAME = me.username

    dp = Dispatcher(storage=MemoryStorage())
    dp.message.outer_middleware(BlockMiddleware())
    dp.callback_query.outer_middleware(BlockMiddleware())
    dp.include_routers(groups.router, relay.admin, relay.private, relay.group, relay.unknown)

    await check_chats(bot, me.id)
    await bot.delete_webhook(drop_pending_updates=True)
    logging.info("Bot ishga tushdi: @%s", config.BOT_USERNAME)
    site = await webpanel.start(bot)
    poster = asyncio.create_task(autopost.scheduler(bot))
    try:
        await dp.start_polling(bot)
    finally:
        poster.cancel()
        if site:
            await site.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
