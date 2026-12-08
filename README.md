# QR NOVA — universal Telegram QR bot

QR NOVA converts any link, text, photo, video, or document into a polished QR-code image. Media is stored by Telegram and the QR opens a deep link that returns the original media through the bot.

## 1. Local run

```bash
cp .env.example .env
# .env ichida BOT_TOKEN va ADMIN_ID ni to'ldiring
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python bot.py
```

`ADMIN_ID` — Telegram numeric user ID. Admin komandalar: `/stats` (faol auditoriya va QR statistikasi), `/users` (oxirgi foydalanuvchilar), `/broadcast matn` (barcha foydalanuvchilarga xabar).

`BOT_BRAND` — QR kartasining yuqorisida ko‘rinadigan brend nomi. Masalan: `QR NOVA`, `QR MASTER` yoki o‘z brendingiz.

`ADMIN_USERNAME` — `/help` ichidagi admin bilan bog‘lanish tugmasi olib boradigan Telegram username.

## 2. Docker deploy

Build and run:

```bash
docker build -t qr-nova .
docker run -d --name qr-nova --restart unless-stopped \
  --env-file .env \
  -v qr-nova-data:/app \
  qr-nova
```

If the hosting platform has an Environment Variables section, add `BOT_TOKEN`, `ADMIN_ID`, and optionally `BOT_BRAND=QR NOVA` there. Start command: `python bot.py`.

## Important

The bot must be running continuously for media QR codes to work. Keep `/app/qr_storage.db` persistent with a volume. Links and short text work without database lookup; media QR codes use the bot deep link and therefore need the bot online.

## Features

- High-resolution QR image with custom QR NOVA card design
- Rounded modules, soft gradient background, scanner-friendly dark contrast
- Photo, video, document, link, and text support
- Media is not exposed in the QR itself; it is returned through Telegram
- No token hardcoded in source code
- Lightweight Docker image and source archive under 20 MB

