import aiosqlite

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id      INTEGER PRIMARY KEY,
    username   TEXT,
    name       TEXT,
    phone      TEXT,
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
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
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


async def save_driver(tg_id: int, username: str | None, name: str, phone: str, car: str):
    await _exec(
        """INSERT INTO users (tg_id, username, name, phone, is_driver, car)
           VALUES (?,?,?,?,1,?)
           ON CONFLICT(tg_id) DO UPDATE SET username=excluded.username,
               name=excluded.name, phone=excluded.phone, is_driver=1, car=excluded.car""",
        (tg_id, username, name, phone, car),
    )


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
