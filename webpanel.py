"""Web admin panel (aiohttp): bot bilan bitta jarayonda va bitta bazada ishlaydi.

Himoya: parol (ADMIN_PASSWORD), imzolangan HttpOnly cookie, har bir POST da CSRF token,
noto'g'ri parolga cheklov, qat'iy CSP.
"""
import hashlib
import hmac
import html
import io
import logging
import re
import time

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiohttp import web

import config
import db
import texts
import webui as ui
from handlers import autopost, groups
from webui import button, form, h, when

log = logging.getLogger("web")

COOKIE = "session"
SESSION_SECONDS = 7 * 24 * 3600
MIN_PASSWORD = 8
CAPTION_LIMIT, TEXT_LIMIT = 1024, 4096
INTERVALS = (2, 4, 6, 12)
KIND = {
    "photo": "🖼 Rasm", "video": "🎬 Video", "voice": "🎤 Ovozli xabar", "audio": "🎵 Audio",
    "document": "📎 Fayl", "sticker": "Stiker", "animation": "GIF", "video_note": "⭕️ Video xabar",
    "contact": "📞 Kontakt", "location": "📍 Joylashuv", "poll": "So'rovnoma",
}

BOT = web.AppKey("bot", Bot)
_fails: dict[str, list[float]] = {}


# ---------- sessiya va himoya ----------
def _sign(value: str) -> str:
    # parol yoki token o'zgarsa, eski sessiyalar bekor bo'ladi
    key = hashlib.sha256(f"{config.ADMIN_PASSWORD}|{config.BOT_TOKEN}".encode()).digest()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def _session(request: web.Request) -> str | None:
    """Yaroqli bo'lsa sessiya qiymati, aks holda None."""
    value = request.cookies.get(COOKIE, "")
    expires, _, sig = value.partition(".")
    if not expires.isdigit() or int(expires) < time.time():
        return None
    return value if hmac.compare_digest(sig, _sign(expires)) else None


def _csrf(request: web.Request) -> str:
    return _sign("csrf:" + request.cookies.get(COOKIE, ""))


def _client_ip(request: web.Request) -> str:
    # Railway proksisi haqiqiy manzilni ro'yxat oxiriga qo'shadi
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.split(",")[-1].strip() or request.remote or "?"


@web.middleware
async def guard(request: web.Request, handler):
    public = request.path == "/login" or request.path.startswith("/static/")
    if not public:
        if not _session(request):
            raise web.HTTPFound("/login")
        if request.method == "POST":
            token = str((await request.post()).get("csrf", ""))
            if not hmac.compare_digest(token.encode(), _csrf(request).encode()):
                raise web.HTTPForbidden(text="CSRF token noto'g'ri. Sahifani yangilang.")
    return await handler(request)


async def _headers(request: web.Request, response: web.StreamResponse) -> None:
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if not request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"


def _html(text: str, status: int = 200) -> web.Response:
    return web.Response(text=text, content_type="text/html", status=status)


async def _page(request: web.Request, title: str, content: str, current: str) -> web.Response:
    return _html(
        ui.page(
            title, content, current=current, csrf=_csrf(request),
            unread=await db.unread_total(), notice=request.query.get("msg", ""),
        )
    )


def _back(url: str, message: str = "") -> web.HTTPFound:
    from urllib.parse import quote

    if message:
        url += ("&" if "?" in url else "?") + "msg=" + quote(message)
    return web.HTTPFound(url)


def _int(request: web.Request, name: str = "id") -> int:
    try:
        return int(request.match_info[name])
    except ValueError:
        raise web.HTTPNotFound()


# ---------- kirish ----------
async def login_form(request: web.Request):
    return _html(ui.login_page())


async def login(request: web.Request):
    ip, now = _client_ip(request), time.time()
    recent = [t for t in _fails.get(ip, []) if now - t < 900]
    if len(recent) >= 5:
        return _html(ui.login_page("Juda ko'p urinish. 15 daqiqadan keyin qayta urining."), 429)
    password = str((await request.post()).get("password", ""))
    if not hmac.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode()):
        _fails[ip] = recent + [now]
        log.warning("Web panel: noto'g'ri parol (%s)", ip)
        return _html(ui.login_page("Parol noto'g'ri."), 401)
    _fails.pop(ip, None)
    expires = str(int(now) + SESSION_SECONDS)
    response = web.HTTPFound("/")
    response.set_cookie(
        COOKIE, f"{expires}.{_sign(expires)}", max_age=SESSION_SECONDS, httponly=True, samesite="Strict",
        secure=request.headers.get("X-Forwarded-Proto", request.scheme) == "https",
    )
    return response


async def logout(request: web.Request):
    response = web.HTTPFound("/login")
    response.del_cookie(COOKIE)
    return response


async def css(request: web.Request):
    return web.Response(text=ui.CSS, content_type="text/css")


async def js(request: web.Request):
    return web.Response(text=ui.JS, content_type="application/javascript")


# ---------- bosh sahifa ----------
async def home(request: web.Request):
    s = await db.panel_stats()
    cards = (
        ("O'qilmagan xabarlar", await db.unread_total(), "/chats"),
        ("Mijozlar", s["clients"], "/users?role=client"),
        ("Shofyorlar", s["drivers"], "/users?role=driver"),
        ("Bugun qo'shilgan", s["new_today"], "/users?role=client"),
        ("Faol guruhlar", s["groups"], "/groups"),
        ("Yoqilgan reklamalar", s["ads"], "/ads"),
        ("Bloklanganlar", s["blocked"], "/users?role=blocked"),
    )
    content = "".join(
        f'<a class="card" href="{url}"><span class="muted">{name}</span><b>{value}</b></a>'
        for name, value, url in cards
    )
    return await _page(request, "Bosh sahifa", f'<div class="stats">{content}</div>', "/")


# ---------- reklamalar ----------
async def ads_page(request: web.Request):
    csrf = _csrf(request)
    ads = await db.list_ads()
    on, hours = await autopost.is_on(), await autopost.interval_hours()
    if not on:
        state = "⏹ Avtopost to'xtatilgan"
    elif not any(a["enabled"] for a in ads):
        state = "Yoqilgan reklama yo'q, hech narsa chiqmaydi"
    else:
        left = await autopost.seconds_left()
        state = f"🟢 Keyingisi {left // 3600} soat {left % 3600 // 60} daqiqadan keyin"
    options = "".join(
        f'<option value="{n}"{" selected" if n == hours else ""}>{n} soatda</option>' for n in INTERVALS
    )
    settings = form(
        "/ads/settings", csrf,
        f'Har <select name="hours">{options}</select> bitta reklama '
        f'<label class="inline"><input type="checkbox" name="on"{" checked" if on else ""}> Avtopost yoqilgan</label> '
        "<button>Saqlash</button>",
        cls="row",
    )
    new = form(
        "/ads/new", csrf,
        '<h2>Yangi reklama</h2><label>Rasm (JPG yoki PNG, ixtiyoriy)</label>'
        '<input type="file" name="image" accept="image/jpeg,image/png">'
        f'<label>Matn (rasm bilan {CAPTION_LIMIT} belgigacha)</label><textarea name="text"></textarea>'
        '<p><button class="primary">Saqlash</button></p>',
        cls="card", extra='enctype="multipart/form-data"',
    )
    items = []
    for a in ads:
        i = a["id"]
        image = f'<img src="/ads/{i}/image" alt="Reklama rasmi">' if a["has_photo"] else ""
        last = (
            time.strftime("%d.%m %H:%M", time.gmtime(a["last_sent"] + 5 * 3600)) if a["last_sent"] else "hali yo'q"
        )
        items.append(
            f'<div class="card ad">{image}<p class="pre">{h(html.unescape(a["text"]))}</p>'
            f'<p class="muted">{"🟢 Yoqilgan" if a["enabled"] else "⚪️ O‘chirib qo‘yilgan"} · oxirgi chiqqan: {last}</p>'
            '<div class="row">'
            + button(f"/ads/{i}/send", csrf, "📤 Hozir yuborish", "green", "Barcha faol guruhlarga hozir yuborilsinmi?")
            + button(f"/ads/{i}/toggle", csrf, "⏸ O'chirib qo'yish" if a["enabled"] else "▶️ Yoqish")
            + button(f"/ads/{i}/delete", csrf, "🗑 O'chirish", "red", "Reklama butunlay o'chirilsinmi?")
            + "</div></div>"
        )
    content = f'<div class="card">{settings}<p class="muted">{state}</p></div>{new}{"".join(items)}'
    return await _page(request, "Reklamalar", content, "/ads")


async def ads_settings(request: web.Request):
    data = await request.post()
    hours = str(data.get("hours", ""))
    if hours in {str(n) for n in INTERVALS}:
        await db.set_setting("interval_hours", hours)
    await db.set_setting("autopost_on", "1" if data.get("on") else "0")
    raise _back("/ads", "Saqlandi")


async def ad_new(request: web.Request):
    data = await request.post()
    text = str(data.get("text", "")).replace("\r\n", "\n").strip()
    upload = data.get("image")
    image = upload.file.read() if isinstance(upload, web.FileField) else b""
    if image and not image.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        raise _back("/ads", "Saqlanmadi: faqat JPG yoki PNG rasm yuklang.")
    if not image and not text:
        raise _back("/ads", "Saqlanmadi: rasm yoki matn kiriting.")
    limit = CAPTION_LIMIT if image else TEXT_LIMIT
    size = len(text.encode("utf-16-le")) // 2  # Telegram uzunlikni shunday o'lchaydi
    if size > limit:
        raise _back("/ads", f"Saqlanmadi: matn {size} belgi, ko'pi bilan {limit}.")
    await db.add_ad(image or None, texts.e(text))
    raise _back("/ads", "Reklama saqlandi. Bot uni navbati bilan o'zi chiqaradi.")


async def _ad(request: web.Request):
    ad = await db.get_ad(_int(request))
    if not ad:
        raise web.HTTPNotFound()
    return ad


async def _telegram_file(bot: Bot, file_id: str) -> bytes:
    """Faylni server orqali oladi (bot token brauzerga chiqmaydi)."""
    buffer = io.BytesIO()
    await bot.download(file_id, destination=buffer)
    return buffer.getvalue()


def _image(data: bytes) -> web.Response:
    kind = "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
    return web.Response(body=data, content_type=kind)


async def ad_image(request: web.Request):
    ad = await _ad(request)
    if ad["image"]:
        return _image(ad["image"])
    if ad["photo_id"]:
        return _image(await _telegram_file(request.app[BOT], ad["photo_id"]))
    raise web.HTTPNotFound()


async def ad_send(request: web.Request):
    sent = await autopost.send_ad(request.app[BOT], await _ad(request))
    raise _back("/ads", f"{sent}/{len(config.MAIN_GROUP_IDS)} guruhga chiqdi.")


async def ad_toggle(request: web.Request):
    ad = await _ad(request)
    await db.set_ad_enabled(ad["id"], not ad["enabled"])
    raise _back("/ads", "Saqlandi")


async def ad_delete(request: web.Request):
    await db.delete_ad((await _ad(request))["id"])
    raise _back("/ads", "Reklama o'chirildi")


# ---------- guruhlar ----------
async def groups_page(request: web.Request):
    csrf = _csrf(request)
    rows = []
    for g in await db.list_groups():
        i = g["chat_id"]
        action = (
            button(f"/groups/{i}/off", csrf, "Chiqarish", "red", "Guruh ro'yxatdan chiqarilsinmi?")
            if g["active"]
            else button(f"/groups/{i}/on", csrf, "➕ Qo'shish", "green")
        )
        rows.append(
            f'<tr><td>{h(g["title"] or "Nomsiz guruh")}<div class="muted">{i}</div></td>'
            f'<td>{"🟢 Faol" if g["active"] else "⚪️ Ro‘yxatda emas"}</td><td>{action}</td></tr>'
        )
    content = (
        '<div class="card"><p class="muted">Faol guruhlarga reklama chiqadi va yozilgan xabarlar tozalanadi. '
        "Yangi guruh qo'shish: botni guruhga admin qiling, u shu ro'yxatda paydo bo'ladi.</p>"
        f'<div class="scroll"><table><tr><th>Guruh</th><th>Holat</th><th></th></tr>{"".join(rows)}</table></div></div>'
    )
    return await _page(request, "Guruhlar", content, "/groups")


async def group_toggle(request: web.Request):
    chat_id, active = _int(request), request.match_info["action"] == "on"
    if not await db.get_group(chat_id) or chat_id == config.ADMIN_GROUP_ID:
        raise web.HTTPNotFound()
    await db.set_group_active(chat_id, active)
    await groups.reload_groups()
    raise _back("/groups", "Guruh qo'shildi" if active else "Guruh chiqarildi")


# ---------- shofyorlar va mijozlar ----------
async def users_page(request: web.Request):
    role = request.query.get("role", "client")
    query = request.query.get("q", "").strip()
    titles = {"client": "Mijozlar", "driver": "Shofyorlar", "blocked": "Bloklanganlar"}
    if role not in titles:
        raise web.HTTPNotFound()
    page = request.query.get("page", "0")
    page = int(page) if page.isdigit() else 0
    size, pager = 30, ""
    if query:
        users = await db.search_users(query, 100)
    elif role == "blocked":
        users = [await db.get_user(b["tg_id"]) or {"tg_id": b["tg_id"], "name": b["name"]}
                 for b in await db.list_blocked()]
    else:
        is_driver = role == "driver"
        total = await db.count_users(is_driver)
        users = await db.page_users(is_driver, page * size, size)
        links = []
        if page:
            links.append(f'<a href="/users?role={role}&page={page - 1}">← Oldingi</a>')
        if (page + 1) * size < total:
            links.append(f'<a href="/users?role={role}&page={page + 1}">Keyingi →</a>')
        pager = f'<div class="row between"><span class="muted">Jami: {total}</span><span>{" ".join(links)}</span></div>'
    rows = []
    for u in users:
        u = dict(u)
        icon = "🚖" if u.get("is_driver") else "🙋"
        rows.append(
            f'<tr><td><a href="/users/{u["tg_id"]}">{icon} {h(u.get("name") or u["tg_id"])}</a>'
            f'<div class="muted">{"@" + h(u["username"]) if u.get("username") else ""}</div></td>'
            f'<td>{h(u.get("phone") or "—")}</td><td>{h(u.get("car") or "—")}</td>'
            f'<td>{when(u.get("last_seen"))}</td></tr>'
        )
    search = (
        f'<form method="get" action="/users" class="row"><input type="hidden" name="role" value="{role}">'
        f'<input name="q" value="{h(query)}" placeholder="Ism, telefon, @username, mashina">'
        "<button>🔎 Qidirish</button></form>"
    )
    table = (
        '<div class="scroll"><table><tr><th>Ism</th><th>Telefon</th><th>Mashina</th><th>Oxirgi</th></tr>'
        f'{"".join(rows)}</table></div>'
        if rows else '<p class="muted">Hech kim yo\'q.</p>'
    )
    title = "Qidiruv natijasi" if query else titles[role]
    return await _page(request, title, f'<div class="card">{search}{table}{pager}</div>', f"/users?role={role}")


def _bubbles(messages) -> str:
    out = []
    for m in messages:
        body = f'<img src="/media/{m["id"]}" alt="Rasm">' if m["kind"] == "photo" else ""
        if m["kind"] not in ("text", "photo"):
            body = f'<b>{KIND.get(m["kind"], h(m["kind"]))}</b>'
        if m["text"]:
            body += f'<div class="pre">{h(m["text"])}</div>'
        out.append(
            f'<div class="msg{"" if m["incoming"] else " out"}">{body}<div class="muted">{when(m["created_at"])}</div></div>'
        )
    return "".join(out) or '<p class="muted">Hali xabar yo\'q.</p>'


async def _user(request: web.Request):
    user = await db.get_user(_int(request))
    if not user:
        raise web.HTTPNotFound()
    return user


async def user_page(request: web.Request):
    u, csrf = await _user(request), _csrf(request)
    uid = u["tg_id"]
    blocked = await db.is_blocked(uid)
    await db.mark_seen(uid)
    if u["started"]:
        compose = form(
            f"/users/{uid}/send", csrf,
            '<textarea name="text" required maxlength="3500" placeholder="Xabar yozing..."></textarea>'
            '<p><button class="primary">Yuborish</button></p>',
            cls="",
        )
    else:
        compose = (
            '<p class="notice bad">Bu odam botni ochmagan. Telegram botga birinchi bo\'lib yozishga '
            "ruxsat bermaydi.</p>"
        )
    chat = (
        f'<div class="card"><h2>Yozishma</h2><div class="chat" data-src="/users/{uid}/messages">'
        f"{_bubbles(await db.messages_of(uid))}</div>{compose}</div>"
    )
    edit = form(
        f"/users/{uid}/save", csrf,
        f'<label>Ism</label><input name="name" value="{h(u["name"])}" maxlength="60">'
        f'<label>Telefon</label><input name="phone" value="{h(u["phone"])}">'
        f'<label>Mashina</label><input name="car" value="{h(u["car"])}" maxlength="60">'
        "<p><button>Saqlash</button></p>",
        cls="",
    )
    actions = button(f"/users/{uid}/role", csrf, "🙋 Mijoz qilish" if u["is_driver"] else "🚖 Shofyor qilish")
    actions += (
        button(f"/users/{uid}/unblock", csrf, "✅ Blokdan chiqarish", "green")
        if blocked else button(f"/users/{uid}/block", csrf, "🚫 Bloklash", "red", "Bloklansinmi?")
    )
    username = f' · <a href="https://t.me/{h(u["username"])}" rel="noreferrer">@{h(u["username"])}</a>' if u["username"] else ""
    info = (
        f'<div class="card"><p><b>{"🚖 Shofyor" if u["is_driver"] else "🙋 Mijoz"}</b>{username}'
        f'{" · 🚫 Bloklangan" if blocked else ""}</p>'
        f'<p class="muted">ID {uid} · xabarlar: {u["msgs"]} · birinchi: {when(u["created_at"])} · '
        f'oxirgi: {when(u["last_seen"])}</p>{edit}<div class="row">{actions}</div></div>'
    )
    role = "driver" if u["is_driver"] else "client"
    return await _page(request, u["name"] or str(uid), chat + info, f"/users?role={role}")


async def user_messages(request: web.Request):
    uid = (await _user(request))["tg_id"]
    await db.mark_seen(uid)
    return _html(_bubbles(await db.messages_of(uid)))


async def user_send(request: web.Request):
    u = await _user(request)
    uid = u["tg_id"]
    text = str((await request.post()).get("text", "")).replace("\r\n", "\n").strip()[:3500]
    if not text or not u["started"]:
        raise _back(f"/users/{uid}", "Yuborilmadi.")
    try:
        await request.app[BOT].send_message(uid, f"💬 <b>Admin:</b>\n{texts.e(text)}")
    except (TelegramForbiddenError, TelegramBadRequest):
        raise _back(f"/users/{uid}", "Xabar yetmadi: u botni to'xtatgan bo'lishi mumkin.")
    await db.add_message(uid, False, "text", text)
    raise _back(f"/users/{uid}")


async def user_save(request: web.Request):
    uid = (await _user(request))["tg_id"]
    data = await request.post()
    name = str(data.get("name", "")).strip()[:60]
    raw_phone = str(data.get("phone", "")).strip()
    phone = texts.parse_phone(raw_phone) if raw_phone else None
    if raw_phone and not phone:
        raise _back(f"/users/{uid}", "Saqlanmadi: telefon raqami noto'g'ri.")
    if name:
        await db.update_user_field(uid, "name", name)
    await db.update_user_field(uid, "phone", phone)
    await db.update_user_field(uid, "car", str(data.get("car", "")).strip()[:60] or None)
    raise _back(f"/users/{uid}", "Saqlandi")


async def user_action(request: web.Request):
    u = await _user(request)
    uid, action = u["tg_id"], request.match_info["action"]
    if action == "role":
        await db.set_is_driver(uid, not u["is_driver"])
    elif action == "block":
        if uid in config.ADMIN_IDS:
            raise _back(f"/users/{uid}", "Adminni bloklab bo'lmaydi.")
        await db.block_user(uid, u["name"] or str(uid))
    else:
        await db.unblock_user(uid)
    raise _back(f"/users/{uid}", "Saqlandi")


# ---------- yozishmalar ----------
async def chats_page(request: web.Request):
    rows = []
    for c in await db.chat_list():
        preview = c["text"] or KIND.get(c["kind"], c["kind"])
        badge = f' <span class="badge">{c["unread"]}</span>' if c["unread"] else ""
        rows.append(
            f'<tr><td><a href="/users/{c["user_id"]}">{"🚖" if c["is_driver"] else "🙋"} '
            f'{h(c["name"] or c["user_id"])}</a>{badge}</td>'
            f'<td class="muted">{"" if c["incoming"] else "Siz: "}{h(re.sub(r"\s+", " ", preview)[:80])}</td>'
            f'<td>{when(c["created_at"])}</td></tr>'
        )
    content = (
        f'<div class="card scroll"><table>{"".join(rows)}</table></div>'
        if rows else '<div class="card muted">Hali yozishma yo\'q.</div>'
    )
    return await _page(request, "Yozishmalar", content, "/chats")


async def media(request: web.Request):
    m = await db.get_message(_int(request))
    if not m or not m["file_id"]:
        raise web.HTTPNotFound()
    return _image(await _telegram_file(request.app[BOT], m["file_id"]))


# ---------- ishga tushirish ----------
def create_app(bot: Bot) -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=11 * 1024 * 1024)
    app[BOT] = bot
    app.on_response_prepare.append(_headers)
    r = app.router
    r.add_get("/", home)
    r.add_get("/login", login_form)
    r.add_post("/login", login)
    r.add_post("/logout", logout)
    r.add_get("/static/app.css", css)
    r.add_get("/static/app.js", js)
    r.add_get("/ads", ads_page)
    r.add_post("/ads/settings", ads_settings)
    r.add_post("/ads/new", ad_new)
    r.add_get("/ads/{id}/image", ad_image)
    r.add_post("/ads/{id}/send", ad_send)
    r.add_post("/ads/{id}/toggle", ad_toggle)
    r.add_post("/ads/{id}/delete", ad_delete)
    r.add_get("/groups", groups_page)
    r.add_post("/groups/{id}/{action:on|off}", group_toggle)
    r.add_get("/users", users_page)
    r.add_get("/users/{id}", user_page)
    r.add_get("/users/{id}/messages", user_messages)
    r.add_post("/users/{id}/send", user_send)
    r.add_post("/users/{id}/save", user_save)
    r.add_post("/users/{id}/{action:role|block|unblock}", user_action)
    r.add_get("/chats", chats_page)
    r.add_get("/media/{id}", media)
    return app


async def start(bot: Bot) -> web.AppRunner | None:
    if len(config.ADMIN_PASSWORD) < MIN_PASSWORD:
        log.warning("Web panel o'chiq: ADMIN_PASSWORD kamida %s belgi bo'lishi kerak", MIN_PASSWORD)
        return None
    runner = web.AppRunner(create_app(bot), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, config.WEB_HOST, config.WEB_PORT).start()
    log.info("✅ Web panel ishga tushdi, port %s", config.WEB_PORT)
    return runner
