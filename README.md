# Taksi guruh boti (sodda rejim)

Bot faqat bitta ish qiladi: **adminlardan boshqa kim yozsa, xabari admin guruhiga boradi, admin reply bilan javob beradi.**

- **Botga yozgan** (shaxsiy chat) → xabar admin guruhiga yuboriladi, yozgan odamga "murojaatingiz qabul qilindi" deyiladi.
- **Asosiy guruhlarga (`MAIN_GROUP_IDS`) oddiy odam yozsa** → xabari guruhdan o'chiriladi, admin guruhiga yuboriladi,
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
ADMIN_IDS=123456789        # ixtiyoriy: javob bera oladigan adminlar
```

- Bot hamma guruhda **admin** bo'lishi va asosiy guruhlarda **"Xabarlarni o'chirish"** huquqiga ega bo'lishi kerak.
- Baza (bloklanganlar, javob bog'lanishlari) saqlanishi uchun Railway'da **Volume** (mount path `/data`) qo'shing,
  `DB_PATH` ni qo'ymang.
- Ishga tushirish: `python main.py`.

## Eski funksiyalar

Shofyor e'loni, buyurtma, profil, til tanlash kodlari `handlers/` ichida qolgan, lekin hozir **ulanmagan**
(`main.py` faqat `handlers/relay.py` ni ishlatadi). Kerak bo'lmasa o'chirib tashlash mumkin.
