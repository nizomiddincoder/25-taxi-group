# Taksi guruh boti (sodda rejim)

Bot adminlardan boshqa kim yozsa xabarini admin guruhiga yuboradi, guruhlarga reklamani o'zi chiqarib turadi va admin paneliga ega.

## Admin paneli (`/admin`)

Admin guruhida ishlaydi; `ADMIN_IDS` da ko'rsatilganlar uchun botning shaxsiy chatida ham.

- **Reklamalar** — qo'shish, ko'rish, yoqish/o'chirish, hozir yuborish. Bot har 4 soatda (2/4/6/12 tanlanadi)
  bitta reklama chiqaradi, bir nechta bo'lsa navbat bilan. Tayyor xabarga reply qilib `/post` ham qo'shadi.
- **Guruhlar** — botni guruhga admin qiling, ro'yxatda paydo bo'ladi; bir tugma bilan qo'shiladi yoki chiqariladi.
- **Shofyorlar / Mijozlar** — botga yoki guruhga yozganlar o'zi ro'yxatga tushadi. Kartochkada telefon,
  mashina, rol, bloklash va **Xabar yozish** (faqat botni ochgan odamlarga).
- **Qidirish**, **Bloklanganlar**, **Statistika**.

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
ADMIN_IDS=123456789        # admin ID lari: javob berish va shaxsiy chatda /admin (ID: botga /id)
```

- Bot hamma guruhda **admin** bo'lishi va asosiy guruhlarda **"Xabarlarni o'chirish"** huquqiga ega bo'lishi kerak.
- Baza (reklamalar, guruhlar, mijozlar, bloklanganlar) saqlanishi uchun Railway'da **Volume** (mount path `/data`) qo'shing,
  `DB_PATH` ni qo'ymang.
- `MAIN_GROUP_IDS` boshlang'ich ro'yxat; keyin guruhlar panel orqali boshqariladi.
- Ishga tushirish: `python main.py`.

## Eski funksiyalar

Shofyor e'loni, buyurtma, profil, til tanlash kodlari `handlers/` ichida qolgan, lekin hozir **ulanmagan**
(`main.py` faqat `relay.py`, `dashboard.py` va `autopost.py` ni ishlatadi). Kerak bo'lmasa o'chirib tashlash mumkin.
