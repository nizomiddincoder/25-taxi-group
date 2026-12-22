import aiosqlite

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id      INTEGER PRIMARY KEY,
    username   TEXT,
    name       TEXT,
    phone      TEXT,
    phone2     TEXT,
    is_driver  INTEGER NOT NULL DEFAULT 0,
    car        TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS trips (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_id    INTEGER NOT NULL,
    from_place   TEXT NOT NULL,
    to_place     TEXT NOT NULL,
    depart       TEXT NOT NULL,
    seats_total  INTEGER NOT NULL,
    seats_left   INTEGER NOT NULL,
    note         TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending',
    group_msg_id INTEGER,
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS trip_posts (
    trip_id    INTEGER NOT NULL,
    chat_id    INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    PRIMARY KEY (trip_id, chat_id)
);
CREATE TABLE IF NOT EXISTS orders (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id  INTEGER NOT NULL,
    trip_id    INTEGER,
    from_place TEXT NOT NULL,
    to_place   TEXT NOT NULL,
    depart     TEXT NOT NULL,
    people     INTEGER NOT NULL,
    status     TEXT NOT NULL DEFAULT 'new',
    taken_by   TEXT,
    driver_id  INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS langs (
    tg_id INTEGER PRIMARY KEY,
    lang  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS blocked_users (
    tg_id      INTEGER PRIMARY KEY,
    name       TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS msg_links (
    admin_msg_id INTEGER PRIMARY KEY,
    client_id    INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ads (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    photo_id  TEXT,
    text      TEXT NOT NULL,
    enabled   INTEGER NOT NULL DEFAULT 1,
    last_sent REAL NOT NULL DEFAULT 0,
    image     BLOB
);
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    incoming   INTEGER NOT NULL,
    kind       TEXT NOT NULL DEFAULT 'text',
    text       TEXT NOT NULL DEFAULT '',
    file_id    TEXT,
    seen       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS messages_user ON messages (user_id, id);
CREATE TABLE IF NOT EXISTS groups (
    chat_id INTEGER PRIMARY KEY,
    title   TEXT,
    active  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


async def _conn():
    db = await aiosqlite.connect(config.DB_PATH)
    db.row_factory = aiosqlite.Row
    return db


async def init():
    db = await _conn()
    try:
        await db.executescript(SCHEMA)
        # eski bazalar uchun: orders.driver_id ustunini qo'shish
        cur = await db.execute("PRAGMA table_info(orders)")
        cols = {r["name"] for r in await cur.fetchall()}
        cur = await db.execute("PRAGMA table_info(users)")
        user_cols = {r["name"] for r in await cur.fetchall()}
        for col, ddl in (
            ("phone2", "TEXT"),
            ("started", "INTEGER NOT NULL DEFAULT 0"),  # botni ochgan (unga yozish mumkin)
            ("msgs", "INTEGER NOT NULL DEFAULT 0"),
            ("last_seen", "TEXT"),
        ):
            if col not in user_cols:
                await db.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
        cur = await db.execute("PRAGMA table_info(ads)")
        if "image" not in {r["name"] for r in await cur.fetchall()}:
            await db.execute("ALTER TABLE ads ADD COLUMN image BLOB")
        if "driver_id" not in cols:
            await db.execute("ALTER TABLE orders ADD COLUMN driver_id INTEGER")
        await db.commit()
    finally:
        await db.close()


async def _one(q: str, args=()):
    db = await _conn()
    try:
        cur = await db.execute(q, args)
        return await cur.fetchone()
    finally:
        await db.close()


async def _all(q: str, args=()):
    db = await _conn()
    try:
        cur = await db.execute(q, args)
        return await cur.fetchall()
    finally:
        await db.close()


async def _exec(q: str, args=()):
    """(lastrowid, rowcount) qaytaradi."""
    db = await _conn()
    try:
        cur = await db.execute(q, args)
        await db.commit()
        return cur.lastrowid, cur.rowcount
    finally:
        await db.close()


# ---------- users ----------
async def get_user(tg_id: int):
    return await _one("SELECT * FROM users WHERE tg_id=?", (tg_id,))


async def save_client(tg_id: int, username: str | None, name: str, phone: str):
    await _exec(
        """INSERT INTO users (tg_id, username, name, phone) VALUES (?,?,?,?)
           ON CONFLICT(tg_id) DO UPDATE SET username=excluded.username,
               name=excluded.name, phone=excluded.phone""",
        (tg_id, username, name, phone),
    )


async def save_driver(
    tg_id: int, username: str | None, name: str, phone: str, car: str, phone2: str | None = None
):
    await _exec(
        """INSERT INTO users (tg_id, username, name, phone, phone2, is_driver, car)
           VALUES (?,?,?,?,?,1,?)
           ON CONFLICT(tg_id) DO UPDATE SET username=excluded.username,
               name=excluded.name, phone=excluded.phone,
               phone2=COALESCE(excluded.phone2, users.phone2),
               is_driver=1, car=excluded.car""",
        (tg_id, username, name, phone, phone2, car),
    )


async def update_user_field(tg_id: int, field: str, value: str | None):
    if field not in {"name", "phone", "phone2", "car"}:
        raise ValueError(field)
    await _exec(f"UPDATE users SET {field}=? WHERE tg_id=?", (value, tg_id))


# ---------- til (lotin / kirill) ----------
async def get_lang_opt(tg_id: int) -> str | None:
    r = await _one("SELECT lang FROM langs WHERE tg_id=?", (tg_id,))
    return r["lang"] if r else None


async def get_lang(tg_id: int) -> str:
    return await get_lang_opt(tg_id) or "lat"


async def set_lang(tg_id: int, lang: str):
    await _exec("INSERT OR REPLACE INTO langs (tg_id, lang) VALUES (?,?)", (tg_id, lang))

# ---------- trips ----------
async def create_trip(driver_id, from_place, to_place, depart, seats, note) -> int:
    rid, _ = await _exec(
        """INSERT INTO trips (driver_id, from_place, to_place, depart,
                              seats_total, seats_left, note)
           VALUES (?,?,?,?,?,?,?)""",
        (driver_id, from_place, to_place, depart, seats, seats, note),
    )
    return rid


async def get_trip(trip_id: int):
    return await _one("SELECT * FROM trips WHERE id=?", (trip_id,))


async def set_trip_status(trip_id: int, new: str, only_from: tuple[str, ...] | None = None) -> bool:
    """Statusni o'zgartiradi. only_from berilsa, faqat shu statuslardan o'tadi."""
    if only_from:
        ph = ",".join("?" * len(only_from))
        _, n = await _exec(
            f"UPDATE trips SET status=? WHERE id=? AND status IN ({ph})",
            (new, trip_id, *only_from),
        )
    else:
        _, n = await _exec("UPDATE trips SET status=? WHERE id=?", (new, trip_id))
    return n > 0


async def add_trip_post(trip_id: int, chat_id: int, msg_id: int):
    await _exec(
        "INSERT OR REPLACE INTO trip_posts (trip_id, chat_id, message_id) VALUES (?,?,?)",
        (trip_id, chat_id, msg_id),
    )


async def trip_posts(trip_id: int):
    return await _all("SELECT chat_id, message_id FROM trip_posts WHERE trip_id=?", (trip_id,))


async def reserve_seats(trip_id: int, n: int) -> bool:
    """O'rinlarni atomik band qiladi; 0 ga tushsa status 'full' bo'ladi."""
    _, rows = await _exec(
        """UPDATE trips
           SET seats_left = seats_left - ?,
               status = CASE WHEN seats_left - ? = 0 THEN 'full' ELSE status END
           WHERE id=? AND status='approved' AND seats_left >= ?""",
        (n, n, trip_id, n),
    )
    return rows > 0


async def driver_active_trips(driver_id: int):
    return await _all(
        "SELECT * FROM trips WHERE driver_id=? AND status IN ('pending','approved','full') "
        "ORDER BY id DESC LIMIT 10",
        (driver_id,),
    )


# ---------- orders ----------
async def create_order(client_id, trip_id, from_place, to_place, depart, people) -> int:
    rid, _ = await _exec(
        """INSERT INTO orders (client_id, trip_id, from_place, to_place, depart, people)
           VALUES (?,?,?,?,?,?)""",
        (client_id, trip_id, from_place, to_place, depart, people),
    )
    return rid


async def get_order(order_id: int):
    return await _one("SELECT * FROM orders WHERE id=?", (order_id,))


async def take_order(order_id: int, who: str) -> bool:
    _, n = await _exec(
        "UPDATE orders SET status='taken', taken_by=? WHERE id=? AND status='new'",
        (who, order_id),
    )
    return n > 0


async def set_order_status(order_id: int, new: str, only_from: tuple[str, ...]) -> bool:
    ph = ",".join("?" * len(only_from))
    _, n = await _exec(
        f"UPDATE orders SET status=? WHERE id=? AND status IN ({ph})", (new, order_id, *only_from)
    )
    return n > 0


async def assign_order(order_id: int, driver_id: int) -> bool:
    """Mustaqil buyurtmaga shofyor biriktiradi (faqat yangi/qabul qilingan holatda)."""
    _, n = await _exec(
        "UPDATE orders SET driver_id=?, status='assigned' "
        "WHERE id=? AND trip_id IS NULL AND status IN ('new','taken')",
        (driver_id, order_id),
    )
    return n > 0


async def release_seats(trip_id: int, n: int):
    """Bekor qilingan buyurtmadagi o'rinlarni e'longa qaytaradi."""
    await _exec(
        """UPDATE trips
           SET seats_left = MIN(seats_total, seats_left + ?),
               status = CASE WHEN status='full' THEN 'approved' ELSE status END
           WHERE id=? AND status IN ('approved','full')""",
        (n, trip_id),
    )


async def open_orders(limit: int = 15):
    return await _all(
        "SELECT * FROM orders WHERE status IN ('new','taken','assigned') ORDER BY id DESC LIMIT ?",
        (limit,),
    )


# ---------- adminga yozilgan xabar -> mijoz (javob berish uchun) ----------
async def link_msg(admin_msg_id: int, client_id: int):
    await _exec(
        "INSERT OR REPLACE INTO msg_links (admin_msg_id, client_id) VALUES (?,?)",
        (admin_msg_id, client_id),
    )


async def linked_client(admin_msg_id: int) -> int | None:
    r = await _one("SELECT client_id FROM msg_links WHERE admin_msg_id=?", (admin_msg_id,))
    return r["client_id"] if r else None


# ---------- panel: mijoz va shofyorlar ----------
async def touch_user(
    tg_id: int, username: str | None, name: str, in_bot: bool, phone: str | None = None, count: int = 1
):
    """Yozgan odamni ro'yxatga oladi. Admin tahrirlagan ism saqlanib qoladi."""
    await _exec(
        """INSERT INTO users (tg_id, username, name, phone, started, msgs, last_seen)
           VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)
           ON CONFLICT(tg_id) DO UPDATE SET username=excluded.username,
               name=COALESCE(users.name, excluded.name),
               phone=COALESCE(excluded.phone, users.phone),
               started=MAX(users.started, excluded.started),
               msgs=users.msgs + excluded.msgs,
               last_seen=CURRENT_TIMESTAMP""",
        (tg_id, username, name, phone, int(in_bot), count),
    )


async def count_users(is_driver: bool) -> int:
    r = await _one("SELECT COUNT(*) FROM users WHERE is_driver=?", (int(is_driver),))
    return r[0]


async def page_users(is_driver: bool, offset: int, limit: int):
    return await _all(
        "SELECT * FROM users WHERE is_driver=? "
        "ORDER BY COALESCE(last_seen, created_at) DESC, tg_id LIMIT ? OFFSET ?",
        (int(is_driver), limit, offset),
    )


async def search_users(query: str, limit: int = 15):
    """Ism, @username, telefon yoki mashina bo'yicha. SQLite LIKE kirillda registrni farqlaydi,
    shuning uchun Python'da solishtiramiz."""
    q = query.lower().lstrip("@").strip()
    digits = "".join(ch for ch in q if ch.isdigit())
    phone_like = len(digits) >= 4 and not any(ch.isalpha() for ch in q)
    found = []
    for u in await _all("SELECT * FROM users ORDER BY COALESCE(last_seen, created_at) DESC"):
        text = " ".join(str(u[k] or "") for k in ("name", "username", "car")).lower()
        phones = f"{u['phone'] or ''} {u['phone2'] or ''}"
        if q in text or (phone_like and digits in phones):
            found.append(u)
            if len(found) == limit:
                break
    return found


async def panel_stats() -> dict:
    async def n(q):
        r = await _one(q)
        return r[0]

    today = "date(created_at,'+5 hours') = date('now','+5 hours')"  # O'zbekiston vaqti
    return {
        "clients": await n("SELECT COUNT(*) FROM users WHERE is_driver=0"),
        "drivers": await n("SELECT COUNT(*) FROM users WHERE is_driver=1"),
        "new_today": await n(f"SELECT COUNT(*) FROM users WHERE {today}"),
        "blocked": await n("SELECT COUNT(*) FROM blocked_users"),
        "groups": await n("SELECT COUNT(*) FROM groups WHERE active=1"),
        "ads": await n("SELECT COUNT(*) FROM ads WHERE enabled=1"),
    }


# ---------- guruhlar ----------
async def add_group(chat_id: int, title: str | None, active: bool):
    """Yangi guruhni yozadi; bor bo'lsa holatiga tegmaydi (o'chirilgani o'chirilgan qoladi)."""
    await _exec(
        "INSERT OR IGNORE INTO groups (chat_id, title, active) VALUES (?,?,?)",
        (chat_id, title, int(active)),
    )
    if title:
        await _exec("UPDATE groups SET title=? WHERE chat_id=?", (title, chat_id))


async def set_group_active(chat_id: int, active: bool):
    await _exec("UPDATE groups SET active=? WHERE chat_id=?", (int(active), chat_id))


async def get_group(chat_id: int):
    return await _one("SELECT * FROM groups WHERE chat_id=?", (chat_id,))


async def list_groups():
    return await _all("SELECT * FROM groups ORDER BY active DESC, title")


# ---------- reklamalar ----------
async def add_ad(image: bytes | None, text: str) -> int:
    rid, _ = await _exec("INSERT INTO ads (image, text) VALUES (?,?)", (image, text))
    return rid


async def set_ad_photo(ad_id: int, photo_id: str):
    """Telegram bergan file_id: keyingi safar rasm qayta yuklanmaydi."""
    await _exec("UPDATE ads SET photo_id=? WHERE id=?", (photo_id, ad_id))


async def get_ad(ad_id: int):
    return await _one("SELECT * FROM ads WHERE id=?", (ad_id,))


async def list_ads():
    return await _all(
        "SELECT id, text, enabled, last_sent, (image IS NOT NULL OR photo_id IS NOT NULL) AS has_photo "
        "FROM ads ORDER BY id DESC LIMIT 50"
    )


async def next_ad():
    """Navbatdagi reklama: eng uzoq vaqt chiqmagani."""
    return await _one("SELECT * FROM ads WHERE enabled=1 ORDER BY last_sent, id LIMIT 1")


async def set_ad_enabled(ad_id: int, flag: bool):
    await _exec("UPDATE ads SET enabled=? WHERE id=?", (int(flag), ad_id))


async def mark_ad_sent(ad_id: int, sent_at: float):
    await _exec("UPDATE ads SET last_sent=? WHERE id=?", (sent_at, ad_id))


async def delete_ad(ad_id: int):
    await _exec("DELETE FROM ads WHERE id=?", (ad_id,))


# ---------- yozishma ----------
async def add_message(user_id: int, incoming: bool, kind: str, text: str, file_id: str | None = None):
    await _exec(
        "INSERT INTO messages (user_id, incoming, kind, text, file_id, seen) VALUES (?,?,?,?,?,?)",
        (user_id, int(incoming), kind, text, file_id, int(not incoming)),
    )


async def messages_of(user_id: int, limit: int = 200):
    rows = await _all("SELECT * FROM messages WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit))
    return list(reversed(rows))


async def get_message(message_id: int):
    return await _one("SELECT * FROM messages WHERE id=?", (message_id,))


async def mark_seen(user_id: int):
    await _exec("UPDATE messages SET seen=1 WHERE user_id=? AND seen=0", (user_id,))


async def unread_total() -> int:
    r = await _one("SELECT COUNT(*) FROM messages WHERE seen=0")
    return r[0]


async def chat_list(limit: int = 100):
    """Har bir odam bilan oxirgi xabar; eng yangisi tepada."""
    return await _all(
        """SELECT m.user_id, m.incoming, m.kind, m.text, m.created_at,
                  u.name, u.username, u.is_driver,
                  (SELECT COUNT(*) FROM messages x WHERE x.user_id=m.user_id AND x.seen=0) AS unread
           FROM messages m LEFT JOIN users u ON u.tg_id=m.user_id
           WHERE m.id IN (SELECT MAX(id) FROM messages GROUP BY user_id)
           ORDER BY m.id DESC LIMIT ?""",
        (limit,),
    )


# ---------- sozlamalar ----------
async def get_setting(key: str, default: str) -> str:
    r = await _one("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


async def set_setting(key: str, value: str):
    await _exec("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, value))


# ---------- bloklash ----------
async def is_blocked(tg_id: int) -> bool:
    return await _one("SELECT 1 FROM blocked_users WHERE tg_id=?", (tg_id,)) is not None


async def block_user(tg_id: int, name: str):
    await _exec("INSERT OR REPLACE INTO blocked_users (tg_id, name) VALUES (?,?)", (tg_id, name))


async def unblock_user(tg_id: int) -> bool:
    _, n = await _exec("DELETE FROM blocked_users WHERE tg_id=?", (tg_id,))
    return n > 0


async def list_blocked():
    return await _all("SELECT * FROM blocked_users ORDER BY created_at DESC LIMIT 30")


async def list_drivers(limit: int = 30):
    return await _all(
        "SELECT * FROM users WHERE is_driver=1 "
        "AND tg_id NOT IN (SELECT tg_id FROM blocked_users) ORDER BY name LIMIT ?",
        (limit,),
    )


async def close_driver_trips(driver_id: int) -> list[int]:
    """Shofyorning faol e'lonlarini yopadi, ID larini qaytaradi."""
    rows = await _all(
        "SELECT id FROM trips WHERE driver_id=? AND status IN ('pending','approved','full')",
        (driver_id,),
    )
    ids = [r["id"] for r in rows]
    for i in ids:
        await set_trip_status(i, "closed")
    return ids


async def stats() -> dict:
    today = "date(created_at,'+5 hours') = date('now','+5 hours')"  # O'zbekiston vaqti
    async def n(q):
        r = await _one(q)
        return r[0]
    return {
        "trips_today": await n(f"SELECT COUNT(*) FROM trips WHERE {today}"),
        "trips_active": await n("SELECT COUNT(*) FROM trips WHERE status='approved'"),
        "trips_pending": await n("SELECT COUNT(*) FROM trips WHERE status='pending'"),
        "orders_today": await n(f"SELECT COUNT(*) FROM orders WHERE {today}"),
        "orders_open": await n("SELECT COUNT(*) FROM orders WHERE status IN ('new','taken','assigned')"),
        "orders_done": await n("SELECT COUNT(*) FROM orders WHERE status='done'"),
        "drivers": await n("SELECT COUNT(*) FROM users WHERE is_driver=1"),
        "blocked": await n("SELECT COUNT(*) FROM blocked_users"),
    }


async def set_is_driver(tg_id: int, flag: bool):
    await _exec("UPDATE users SET is_driver=? WHERE tg_id=?", (1 if flag else 0, tg_id))
