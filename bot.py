import asyncio
import logging
import os
import secrets
from pathlib import Path

import aiosqlite
import qrcode
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv
from PIL import Image, ImageDraw

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
BRAND = os.getenv("BOT_BRAND", "QR NOVA").strip()[:24]
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "Annazarov511").strip().lstrip("@")
DB_PATH = Path(os.getenv("DB_PATH", "qr_storage.db"))
QR_DIR = Path("generated_qr")
QR_DIR.mkdir(exist_ok=True)

router = Router()
bot_username = ""
bot_instance: Bot | None = None


async def db_init() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """CREATE TABLE IF NOT EXISTS payloads (
                code TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                value TEXT NOT NULL,
                caption TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        await db.execute(
            """CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT DEFAULT '',
                full_name TEXT DEFAULT '',
                first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        await db.commit()


async def touch_user(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO users(user_id,username,full_name) VALUES(?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,
               full_name=excluded.full_name,last_seen=CURRENT_TIMESTAMP""",
            (user.id, user.username or "", user.full_name[:120]),
        )
        await db.commit()


async def save_payload(user_id: int, kind: str, value: str, caption: str = "") -> str:
    code = secrets.token_urlsafe(7).replace("-", "_").replace("/", "_")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO payloads(code,user_id,kind,value,caption) VALUES(?,?,?,?,?)",
            (code, user_id, kind, value, caption[:900]),
        )
        await db.commit()
    return code


async def get_payload(code: str):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT kind,value,caption FROM payloads WHERE code=?", (code,))
        return await cur.fetchone()


def make_qr(data: str, label: str, code: str = "") -> Path:
    """Create only the QR itself: clean, high-resolution, scanner-friendly."""
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=24, border=4)
    qr.add_data(data)
    qr.make(fit=True)
    image = qr.make_image(fill_color=(8, 18, 38), back_color="white").convert("RGB")
    # QR kod kvadrat va o‘qilishi oson bo‘lishi uchun 1200px gacha kattalashtiriladi.
    target = min(1200, max(image.size))
    image = image.resize((target, target), Image.Resampling.NEAREST)
    out = QR_DIR / f"qr_{secrets.token_hex(8)}.png"
    image.save(out, "PNG", optimize=True)
    return out


async def send_qr(message: Message, data: str, label: str, code: str = "") -> None:
    image = make_qr(data, label, code)
    try:
        await message.answer_photo(FSInputFile(image))
    finally:
        image.unlink(missing_ok=True)


@router.message(CommandStart())
async def start(message: Message):
    await touch_user(message)
    args = (message.text or "").split(maxsplit=1)
    if len(args) > 1:
        record = await get_payload(args[1])
        if record:
            kind, value, caption = record
            if kind == "photo":
                await message.answer_photo(value, caption=caption or "QR NOVA orqali ochildi ✨")
            elif kind == "video":
                await message.answer_video(value, caption=caption or "QR NOVA orqali ochildi ✨")
            elif kind == "document":
                await message.answer_document(value, caption=caption or "QR NOVA orqali ochildi ✨")
            else:
                await message.answer(value)
            return
    await message.answer(
        f"👋 <b>{BRAND}</b> ga xush kelibsiz!\n\n"
        "Rasm, video, fayl, link yoki oddiy matn yuboring — men uni chiroyli QR-kodga aylantiraman.\n\n"
        "📌 Media QR kodi skaner qilinganda shu bot orqali original faylni qaytaradi.\n"
        "🔒 Token va ma’lumotlaringiz ochiq QR ichiga yozilmaydi.",
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def help_cmd(message: Message):
    await touch_user(message)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👨‍💻 Admin bilan bog‘lanish", url=f"https://t.me/{ADMIN_USERNAME}")]
        ]
    )
    await message.answer(
        "🆘 <b>Yordam</b>\n\n"
        "Link, matn, rasm, video yoki fayl yuboring — bot uni QR-kodga aylantiradi.\n\n"
        "Savol yoki muammo bo‘lsa, admin bilan bog‘laning:\n"
        f"👤 <a href=\"https://t.me/{ADMIN_USERNAME}\">@{ADMIN_USERNAME}</a>\n\n"
        "Admin sizga yordam beradi.",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


@router.message(Command("stats"))
async def stats(message: Message):
    await touch_user(message)
    if message.from_user.id != ADMIN_ID:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_seen >= datetime('now','-1 day')")
        active_day = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE last_seen >= datetime('now','-7 day')")
        active_week = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE date(last_seen)=date('now')")
        active_today = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM payloads")
        total_qr = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM payloads WHERE kind IN ('photo','video','document')")
        media_qr = (await cur.fetchone())[0]
    await message.answer(
        "📊 <b>QR NOVA ADMIN PANEL</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{total_users}</b>\n"
        f"🟢 Faol bugun: <b>{active_today}</b>\n"
        f"⚡ Faol 24 soatda: <b>{active_day}</b>\n"
        f"📅 Faol 7 kunda: <b>{active_week}</b>\n"
        f"🔳 Jami QR: <b>{total_qr}</b>\n"
        f"🎞 Media QR: <b>{media_qr}</b>\n\n"
        "Komandalar: /users, /broadcast matn",
        parse_mode="HTML",
    )


@router.message(Command("users"))
async def users_cmd(message: Message):
    await touch_user(message)
    if message.from_user.id != ADMIN_ID:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id,username,full_name,last_seen FROM users ORDER BY last_seen DESC LIMIT 20")
        rows = await cur.fetchall()
    if not rows:
        await message.answer("Hozircha foydalanuvchilar yo‘q.")
        return
    lines = ["👥 <b>Oxirgi 20 foydalanuvchi</b>"]
    for user_id, username, full_name, last_seen in rows:
        who = f"@{username}" if username else full_name or "Noma’lum"
        lines.append(f"• {who} — <code>{user_id}</code>\n  {last_seen}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(Command("broadcast"))
async def broadcast_cmd(message: Message):
    await touch_user(message)
    if message.from_user.id != ADMIN_ID:
        return
    text = (message.text or "").partition(" ")[2].strip()
    if not text:
        await message.answer("Format: /broadcast Sizning xabaringiz")
        return
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT user_id FROM users")
        user_ids = [row[0] for row in await cur.fetchall()]
    sent = failed = 0
    for user_id in user_ids:
        try:
            await bot_instance.send_message(user_id, text)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await message.answer(f"📣 Broadcast yakunlandi. Yuborildi: {sent}, yetkazilmadi: {failed}")


@router.message(F.photo)
async def photo_handler(message: Message):
    await touch_user(message)
    code = await save_payload(message.from_user.id, "photo", message.photo[-1].file_id, message.caption or "")
    await send_qr(message, f"https://t.me/{bot_username}?start={code}", "Rasm", code)


@router.message(F.video)
async def video_handler(message: Message):
    await touch_user(message)
    code = await save_payload(message.from_user.id, "video", message.video.file_id, message.caption or "")
    await send_qr(message, f"https://t.me/{bot_username}?start={code}", "Video", code)


@router.message(F.document)
async def document_handler(message: Message):
    await touch_user(message)
    code = await save_payload(message.from_user.id, "document", message.document.file_id, message.caption or "")
    await send_qr(message, f"https://t.me/{bot_username}?start={code}", "Fayl", code)


@router.message(F.text)
async def text_handler(message: Message):
    await touch_user(message)
    value = message.text.strip()
    if not value:
        return
    if len(value) > 700 or value.startswith(("http://", "https://")) and len(value) > 700:
        code = await save_payload(message.from_user.id, "text", value)
        data = f"https://t.me/{bot_username}?start={code}"
        label = "Uzun matn"
    else:
        data, label, code = value, ("Link" if value.startswith(("http://", "https://")) else "Matn"), ""
    await send_qr(message, data, label, code)


async def main():
    global bot_username, bot_instance
    if not TOKEN or TOKEN == "put_your_telegram_bot_token_here":
        raise RuntimeError("BOT_TOKEN .env faylida ko'rsatilmagan")
    await db_init()
    bot = Bot(TOKEN)
    bot_instance = bot
    me = await bot.get_me()
    bot_username = me.username
    dp = Dispatcher()
    dp.include_router(router)
    logging.info("QR NOVA started as @%s", bot_username)
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())

