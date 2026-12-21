"""O'zbekcha lotin <-> kirill o'giruvchi (joy nomlari, ism va oddiy gaplar uchun)."""
import re

_APOS = "'`’‘ʻʼ´"
_VOWELS_LAT = set("aeiouAEIOU")
_VOWELS_CYR = set("аеёиоуэюяўАЕЁИОУЭЮЯЎ")

_CYR_RE = re.compile(r"[\u0400-\u04FF]")


def has_cyr(text: str) -> bool:
    return bool(_CYR_RE.search(text or ""))


def _case(src: str, out: str) -> str:
    return out.upper() if src.isupper() else out


# ---------------- lotin -> kirill ----------------
_LAT2CYR = {
    "a": "а", "b": "б", "d": "д", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж",
    "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р",
    "s": "с", "t": "т", "u": "у", "v": "в", "x": "х", "y": "й", "z": "з", "c": "к",
    "w": "в",
}


def to_cyr(text: str) -> str:
    s = text or ""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        low = ch.lower()
        nxt = s[i + 1] if i + 1 < n else ""
        nlow = nxt.lower()

        if not ch.isalpha() and ch not in _APOS:
            out.append(ch)
            i += 1
            continue

        # o' va g'
        if low in ("o", "g") and nxt and nxt in _APOS:
            out.append(_case(ch, "ў" if low == "o" else "ғ"))
            i += 2
            continue
        # sh, ch
        if low == "s" and nlow == "h":
            out.append(_case(ch, "ш"))
            i += 2
            continue
        if low == "c" and nlow == "h":
            out.append(_case(ch, "ч"))
            i += 2
            continue
        # yo, yu, ya, ye
        if low == "y" and nlow in ("o", "u", "a", "e"):
            after = s[i + 2] if i + 2 < n else ""
            if not (nlow == "o" and after and after in _APOS):  # "yo'l" -> йўл
                out.append(_case(ch, {"o": "ё", "u": "ю", "a": "я", "e": "е"}[nlow]))
                i += 2
                continue
        # e: so'z boshida yoki unlidan keyin -> э, aks holda -> е
        if low == "e":
            prev = s[i - 1] if i > 0 else ""
            out.append(_case(ch, "э" if (not prev.isalpha() or prev in _VOWELS_LAT) else "е"))
            i += 1
            continue
        # ayirish belgisi: unlidan keyingi apostrof
        if ch in _APOS:
            prev = s[i - 1] if i > 0 else ""
            out.append("ъ" if prev in _VOWELS_LAT else ch)
            i += 1
            continue
        if low in _LAT2CYR:
            out.append(_case(ch, _LAT2CYR[low]))
        else:
            out.append(ch)
        i += 1
    return "".join(out)


# ---------------- kirill -> lotin ----------------
_CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ж": "j", "з": "z", "и": "i",
    "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "shch", "ъ": "'", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h", "ё": "yo",
}


def to_lat(text: str) -> str:
    s = text or ""
    out: list[str] = []
    n = len(s)
    for i, ch in enumerate(s):
        low = ch.lower()
        if low == "е":
            prev = s[i - 1] if i > 0 else ""
            res = "ye" if (not prev.isalpha() or prev in _VOWELS_CYR or prev in ("ъ", "Ъ")) else "e"
        elif low in _CYR2LAT:
            res = _CYR2LAT[low]
        else:
            out.append(ch)
            continue
        if ch.isupper() and res:
            prev_up = i > 0 and s[i - 1].isupper()
            next_up = i + 1 < n and s[i + 1].isupper()
            res = res.upper() if (prev_up or next_up) else res[0].upper() + res[1:]
        out.append(res)
    return "".join(out)


def both(text: str) -> tuple[str, str]:
    """(lotin, kirill) ko'rinishini qaytaradi, matn qaysi yozuvda bo'lishidan qat'i nazar."""
    # so'z-so'z: bir gapda ikkala yozuv aralash bo'lsa ham to'g'ri chiqadi
    lat_parts: list[str] = []
    cyr_parts: list[str] = []
    for tok in re.split(r"(\s+)", text or ""):
        if has_cyr(tok):
            lat_parts.append(to_lat(tok))
            cyr_parts.append(tok)
        else:
            lat_parts.append(tok)
            cyr_parts.append(to_cyr(tok))
    return "".join(lat_parts), "".join(cyr_parts)


# Telegram HTML ichida faqat oddiy matnni o'giradi (teg, entity, @username, havolalar tegilmaydi)
_PROTECT = re.compile(r"(<[^>]*>|&[#a-zA-Z0-9]+;|@\w+|https?://\S+)")


def html_to_cyr(text: str) -> str:
    out = []
    for part in _PROTECT.split(text or ""):
        if _PROTECT.fullmatch(part or ""):
            out.append(part)
        else:
            out.append(to_cyr(part))
    return "".join(out)
