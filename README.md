# Taksi guruh boti

Shofyorlar e'lon beradi → admin guruhida tasdiqlanadi → 3 ta guruhga chiqadi → mijoz "Buyurtma berish" bosadi →
admin guruhiga buyurtma tushadi. Mijoz mustaqil buyurtma ham bera oladi.

## Sozlash

1. **BotFather** da bot yarating, tokenni oling.
2. **1 ta Admin guruhi** (buyurtmalar va mijoz xabarlari shu yerga tushadi) va e'lon chiqadigan
   **3 ta asosiy guruh** (`MAIN_GROUP_IDS` da vergul bilan). Botni hammasiga qo'shing va **admin** qiling.
3. Guruh ID sini bilish uchun botni ishga tushirib, har bir guruhda `/id` yozing.
4. `.env.example` ni `.env` ga nusxalab, to'ldiring.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env   # so'ng .env ni tahrirlang
.\.venv\Scripts\python main.py
```

## Railway'ga joylash

1. Loyihani GitHub'ga yuklang (`.env` va `.venv` `.gitignore` da, yuklanmaydi), Railway'da
   **New Project → Deploy from GitHub repo**. (Yoki CLI: `railway up`.)
2. Servis → **Variables → Raw Editor** ga [.env.example](.env.example) dagi qatorlarni o'z
   qiymatlaringiz bilan tashlang (tirnoqsiz) va **Update Variables** bosing.
3. **Baza uchun Volume (majburiy):** servis → **Settings → Volumes → Add Volume**, Mount path: `/data`.
   Bot bazani avtomatik `/data/taxi.db` ga yozadi (`RAILWAY_VOLUME_MOUNT_PATH` orqali).
   Volume bo'lmasa, har deploy'da e'lonlar va foydalanuvchilar o'chib ketadi.
   Railway'da `DB_PATH` ni **qo'shmang** (yoki `/data/taxi.db` qilib qo'ying).
4. Bot web emas, worker: domen yoki port kerak emas. Boshlash buyrug'i `railway.json` da (`python main.py`).
5. **Faqat 1 nusxa** ishlashi kerak. Lokal botni to'xtating, aks holda "Conflict: terminated by
   other getUpdates" xatosi chiqadi.
6. Loglarda `Bot ishga tushdi: @...` chiqsa tayyor.

## Foydalanish

- **Shofyor:** botda `📢 E'lon berish` → (birinchi marta ro'yxatdan o'tadi) → qayerdan, qayerga, vaqt,
  nechta odam. `📋 E'lonlarim` orqali e'lonni yopadi.
- **Admin:** yangi e'lon avval admin guruhiga tushadi: `✅ Tasdiqlash` (3 guruhga chiqadi) yoki
  `❌ Rad etish`. Tasdiqlangandan keyin ham `🗑 Guruhdan o'chirish` bor. Buyurtmada `🙋 Men qabul qildim`.
- **Mijoz:** guruhdagi e'londa `🚖 Buyurtma berish` → bot telefonni so'raydi (ism Telegramdan
  olinadi) → necha kishi.
- **Guruhga yozilgan xabarlar:** adminlardan boshqa kim yozsa, xabar adminga yuboriladi va guruhdan
  o'chiriladi (guruhda 15 soniyalik "adminga yuborildi" izohi chiqadi). Shofyorlarning erkin xabarlari
  o'chiriladi, ular e'lonni faqat bot orqali beradi.
- **Til (lotin / kirill):** birinchi `/start` da foydalanuvchi tilni tanlaydi, keyin qayta so'ralmaydi.
  Bot shu foydalanuvchiga butun matn va tugmalarni tanlangan yozuvda yuboradi. `👤 Profilim` dan o'zgartiriladi.
- **Qayta so'ramaydi:** ism va telefon bir marta olinadi; keyingi buyurtmalarda to'g'ridan-to'g'ri
  "qayerdan" so'raladi. Shofyor ham bir marta ro'yxatdan o'tadi.
- **Qo'shimcha telefon:** ro'yxatdan o'tishda (ixtiyoriy) yoki `👤 Profilim` → `➕ Qo'shimcha raqam`.
  Ikkala raqam e'londa, admin va shofyor/mijoz xabarlarida ko'rsatiladi.
- **Rolni o'zgartirish:** `👤 Profilim` → `🚖 Shofyor bo'lish` (faqat mashina so'raladi) yoki `🙋 Mijoz bo'lish`
  (faol e'lonlar yopilib, guruhlardan o'chiriladi). Mijoz "E'lon berish" ni bossa ham shofyor bo'lish boshlanadi.
- **Profilim:** ism, telefon, qo'shimcha raqam, mashina (shofyor), til: hammasini o'zgartirish mumkin.
- **Admin paneli:** admin guruhida `/admin` → ochiq buyurtmalar, statistika, shofyorlar (bloklash),
  bloklanganlar (blokdan chiqarish).
- **Shofyor biriktirish:** mustaqil buyurtmada `🚖 Shofyor biriktirish` → shofyorni tanlang; shofyorga
  mijoz ma'lumoti, mijozga shofyor ma'lumoti yuboriladi. Keyin `✅ Bajarildi` / `❌ Bekor qilish`
  (e'londan buyurtma bekor qilinsa, o'rinlar e'longa qaytadi).
- **Mijozga javob:** admin guruhidagi mijoz/buyurtma xabariga **reply** qilib yozing: bot mijozga yetkazadi
  (mijoz botni bir marta ochgan bo'lishi kerak). Yetgan bo'lsa 👍 qo'yiladi.
- **Bloklash:** `🚫 Bloklash` tugmasi. Bloklangan odamning guruhdagi xabari jimgina o'chiriladi, botdan
  foydalana olmaydi; bloklangan shofyorning faol e'lonlari guruhlardan olib tashlanadi.
- **Tugma ranglari:** yashil (asosiy amal), ko'k (ikkinchi darajali), qizil (bekor/o'chirish/bloklash).
- **Muhim:** botga barcha asosiy guruhlarda **"Xabarlarni o'chirish"** huquqini bering.
  Bu qoidalar 3 ta guruhning hammasida ishlaydi; admin guruhidagi `🗑` e'lonni 3 guruhdan ham o'chiradi.

## Eslatmalar

- Shofyorga xabar borishi uchun u botni bir marta ochgan bo'lishi kerak (e'lon berish uchun baribir ochadi).
- Holatlar (FSM) xotirada saqlanadi: bot qayta ishga tushsa, yarim to'ldirilgan formalar yo'qoladi,
  baza (`taxi.db`) esa saqlanadi.
- Vaqt erkin matn, shuning uchun e'lonlar avtomatik muddati tugamaydi: shofyor `E'lonlarim` orqali yopadi.
