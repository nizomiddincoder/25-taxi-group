# Taksi guruh boti (sodda rejim)

Bot adminlardan boshqa kim yozsa xabarini admin guruhiga yuboradi, guruhlarga reklamani o'zi chiqarib turadi va web admin paneliga ega.

## Web admin panel

Bot bilan bitta serverda ishlaydigan alohida sayt. Yoqish (Railway):

1. **Variables** ga `ADMIN_PASSWORD=...` qo'shing (kamida 8 belgi; uzun va boshqa joyda ishlatilmagan parol).
2. **Settings → Networking → Generate Domain**: chiqqan manzil panelingiz.

Bo'limlar: yozishmalar (chat), reklamalar, guruhlar, shofyorlar, mijozlar, bloklanganlar, statistika.

- Bot har 4 soatda (2/4/6/12 tanlanadi) bitta reklama chiqaradi, bir nechta bo'lsa navbat bilan.
- Guruh qo'shish: botni guruhga admin qiling, «Guruhlar» bo'limida tasdiqlang.
- Botga yoki guruhga yozganlar o'zi ro'yxatga tushadi. Panel orqali faqat botni ochgan odamga yozish mumkin.
- Yozishma tarixi shu yangilanishdan keyingi xabarlardan boshlanadi.

Lokal sinash: `.env` ga `ADMIN_PASSWORD` yozib, `python main.py` → http://localhost:8080

## Xabarlar

- **Botga yozgan** (shaxsiy chat) → xabar admin guruhiga yuboriladi, yozgan odamga "murojaatingiz qabul qilindi" deyiladi.
- **Asosiy guruhlarga oddiy odam yozsa** → xabari guruhdan o'chiriladi, admin guruhiga yuboriladi,
  guruhda 30 soniyalik "murojaatingiz qabul qilindi, hozir javob yozishadi" izohi chiqadi.
- **Guruh adminlari** (egasi ham, shofyor bo'lsa ham) guruhga istalgancha yoza oladi.
- **Admin guruhida** mijoz xabariga **reply** qilsangiz, javob o'sha odamga yetadi (👍 belgisi chiqadi).
  `🚫 Bloklash` tugmasi bilan spamerni bloklash mumkin (xabarlari jimgina o'chiriladi), `✅ Blokdan chiqarish` bilan qaytariladi.
- `/id` — istalgan chatning ID sini ko'rsatadi.

## Sozlash (Railway → Variables → Raw Editor)

```
BOT_TOKEN=...
ADMIN_GROUP_ID=-100...
MAIN_GROUP_IDS=-100...,-100...,-100...
ADMIN_IDS=123456789        # admin ID lari: admin guruhida javob bera oladiganlar
```

- Bot hamma guruhda **admin** bo'lishi va asosiy guruhlarda **"Xabarlarni o'chirish"** huquqiga ega bo'lishi kerak.
- Baza (reklamalar, guruhlar, mijozlar, bloklanganlar) saqlanishi uchun Railway'da **Volume** (mount path `/data`) qo'shing,
  `DB_PATH` ni qo'ymang.
- `MAIN_GROUP_IDS` boshlang'ich ro'yxat; keyin guruhlar panel orqali boshqariladi.
- Ishga tushirish: `python main.py`.

## Eski funksiyalar

Shofyor e'loni, buyurtma, profil, til tanlash kodlari `handlers/` ichida qolgan, lekin hozir **ulanmagan**
(`main.py` faqat `relay.py`, `groups.py` va `autopost.py` ni ishlatadi). Kerak bo'lmasa o'chirib tashlash mumkin.
