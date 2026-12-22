import os

from dotenv import load_dotenv

# Lokal ishga tushirishda .env o'qiladi; Railway'da o'zgaruvchilar to'g'ridan-to'g'ri muhitdan keladi
load_dotenv()


def _get(name: str, default: str = "") -> str:
    # Raw Editor'da qiymat tirnoq bilan yozilgan bo'lsa ham ishlasin
    return os.getenv(name, default).strip().strip('"').strip("'").strip()


def _req(name: str) -> str:
    v = _get(name)
    if not v:
        raise SystemExit(f"{name} o'zgaruvchisi to'ldirilmagan (README va .env.example ga qarang)")
    return v


def _int(name: str) -> int:
    v = _req(name)
    try:
        return int(v)
    except ValueError:
        raise SystemExit(f"{name} butun son bo'lishi kerak (masalan -1001234567890), hozir: {v!r}")


def _db_path() -> str:
    explicit = _get("DB_PATH")
    if explicit:
        path = explicit
    else:
        # Railway Volume ulangan bo'lsa, baza shu yerda saqlanadi (deploy'da o'chib ketmaydi)
        vol = _get("RAILWAY_VOLUME_MOUNT_PATH")
        path = os.path.join(vol, "taxi.db") if vol else "taxi.db"
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    return path


def _group_ids() -> list[int]:
    """MAIN_GROUP_IDS=-100..,-100..,-100.. (eski MAIN_GROUP_ID ham ishlaydi)."""
    raw = _get("MAIN_GROUP_IDS") or _get("MAIN_GROUP_ID")
    if not raw:
        raise SystemExit("MAIN_GROUP_IDS to'ldirilmagan (vergul bilan guruh ID lari)")
    ids: list[int] = []
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        if not part.strip():
            continue
        try:
            n = int(part)
        except ValueError:
            raise SystemExit(f"MAIN_GROUP_IDS da noto'g'ri ID: {part!r}")
        if n not in ids:
            ids.append(n)
    return ids


BOT_TOKEN = _req("BOT_TOKEN")
ADMIN_GROUP_ID = _int("ADMIN_GROUP_ID")
MAIN_GROUP_IDS = _group_ids()
ADMIN_IDS = {int(x) for x in _get("ADMIN_IDS").split(",") if x.strip()}
DB_PATH = _db_path()
# web admin panel: parol bo'lmasa sayt ishga tushmaydi
ADMIN_PASSWORD = _get("ADMIN_PASSWORD")
WEB_HOST = _get("WEB_HOST") or "0.0.0.0"
WEB_PORT = int(_get("PORT") or 8080)  # Railway PORT ni o'zi beradi
# avtopost oralig'i (soat)
POST_INTERVAL_HOURS = max(1, int(_get("POST_INTERVAL_HOURS") or 4))

# main.py ishga tushganda to'ldiriladi
BOT_USERNAME = ""
