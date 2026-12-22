"""Avtopost: bot yoqilgan reklamalarni asosiy guruhlarga o'zi chiqarib turadi.

Har N soatda BITTA reklama chiqadi; bir nechta bo'lsa navbat bilan (eng uzoq chiqmagani birinchi).
Reklamalar web admin panel orqali boshqariladi.
"""
import asyncio
import logging
import time

from aiogram import Bot
from aiogram.types import BufferedInputFile

import config
import db

log = logging.getLogger(__name__)


async def interval_hours() -> int:
    return int(await db.get_setting("interval_hours", str(config.POST_INTERVAL_HOURS)))


async def is_on() -> bool:
    return await db.get_setting("autopost_on", "1") == "1"


async def send_ad(bot: Bot, ad) -> int:
    """Reklamani barcha asosiy guruhlarga yuboradi. Nechta guruhga yetganini qaytaradi."""
    # yuborishdan OLDIN belgilaymiz: xato bo'lsa ham har daqiqada qayta-qayta yubormaydi
    now = time.time()
    await db.mark_ad_sent(ad["id"], now)
    await db.set_setting("last_post", str(now))
    sent = 0
    file_id = ad["photo_id"]
    for chat_id in list(config.MAIN_GROUP_IDS):
        try:
            if file_id or ad["image"]:
                photo = file_id or BufferedInputFile(ad["image"], "reklama.jpg")
                msg = await bot.send_photo(chat_id, photo, caption=ad["text"] or None)
                if not file_id:
                    file_id = msg.photo[-1].file_id
                    await db.set_ad_photo(ad["id"], file_id)
            else:
                await bot.send_message(chat_id, ad["text"])
            sent += 1
        except Exception:
            log.exception("Reklama guruhga chiqmadi: %s", chat_id)
    return sent


async def seconds_left() -> int:
    last = float(await db.get_setting("last_post", "0"))
    return max(0, int(last + await interval_hours() * 3600 - time.time()))


async def tick(bot: Bot) -> None:
    """Vaqti kelgan bo'lsa, navbatdagi reklamani yuboradi."""
    if not await is_on() or await seconds_left() > 0:
        return
    ad = await db.next_ad()
    if not ad:
        return
    sent = await send_ad(bot, ad)
    log.info("Reklama #%s: %s/%s guruhga chiqdi", ad["id"], sent, len(config.MAIN_GROUP_IDS))


async def scheduler(bot: Bot) -> None:
    """Har daqiqada tekshiradi. Oxirgi yuborilgan vaqt bazada, shuning uchun qayta ishga tushsa
    ham jadval saqlanadi."""
    while True:
        try:
            await tick(bot)
        except Exception:
            log.exception("Avtopost xatosi")
        await asyncio.sleep(60)
