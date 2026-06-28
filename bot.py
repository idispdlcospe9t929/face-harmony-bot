"""
FaceHarmony Bot — Telegram-бот (aiogram 3.x)

Команды:
  /start   — приветствие + кнопка Mini App
  /history — последние результаты
  /help    — инструкция
  
Обработчики:
  photo    — анализ фото с лицом
"""
import asyncio
import logging
from pathlib import Path

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.types import (InlineKeyboardMarkup, InlineKeyboardButton,
                            Message, WebAppInfo)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import BOT_TOKEN, WEBAPP_URL, PHOTOS_DIR, DELETE_AFTER_PROCESSING
from database import Database
from face_analyzer import FaceAnalyzer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

bot      = Bot(token=BOT_TOKEN, parse_mode="Markdown")
dp       = Dispatcher()
db       = Database()
analyzer = FaceAnalyzer()

PHOTOS_DIR.mkdir(exist_ok=True)

# ─── Клавиатуры ───────────────────────────────────────────────────────────────

def kb_start() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if WEBAPP_URL:
        b.button(text="🔍 Открыть FaceHarmony App",
                 web_app=WebAppInfo(url=WEBAPP_URL))
    b.button(text="📸 Как отправить фото?", callback_data="howto")
    b.adjust(1)
    return b.as_markup()


def kb_results(result_id: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if WEBAPP_URL:
        url = f"{WEBAPP_URL}?result={result_id}"
        b.button(text="📊 Подробный анализ (Mini App)",
                 web_app=WebAppInfo(url=url))
    b.button(text="🔁 Проанализировать другое фото", callback_data="retry")
    b.button(text="📋 История результатов", callback_data="history")
    b.adjust(1)
    return b.as_markup()


# ─── Команды ──────────────────────────────────────────────────────────────────

@dp.message(CommandStart())
async def cmd_start(msg: Message):
    await msg.answer(
        "👤 *FaceHarmony — анализ гармонии лица*\n\n"
        "Оцениваю *42 параметра*: симметрию, пропорции, "
        "половой диморфизм и состояние кожи.\n\n"
        "📌 *Как пользоваться:*\n"
        "1️⃣ Отправь чёткое фото *анфас*\n"
        "2️⃣ Подожди 10–15 секунд\n"
        "3️⃣ Получи детальный отчёт\n\n"
        "🔒 Фото удаляются сразу после анализа. "
        "Данные не покидают устройство.",
        reply_markup=kb_start(),
    )


@dp.message(Command("help"))
async def cmd_help(msg: Message):
    await msg.answer(
        "*📖 Справка FaceHarmony*\n\n"
        "*Категории анализа:*\n"
        "• 🔄 Симметрия — 8 параметров\n"
        "• 📐 Пропорции — 14 параметров\n"
        "• ⚥ Половой диморфизм — 4 параметра\n"
        "• 🔲 Угловатость — 3 параметра\n"
        "• 🌿 Динамика кожи — 6 параметров (в разработке)\n\n"
        "*Требования к фото:*\n"
        "• Анфас, без наклона головы\n"
        "• Равномерное освещение\n"
        "• Без очков и масок\n"
        "• Нейтральное выражение лица\n"
        "• Разрешение не менее 400×400 px\n\n"
        "*Команды:*\n"
        "/start — главное меню\n"
        "/history — история анализов\n"
        "/help — эта справка"
    )


@dp.message(Command("history"))
async def cmd_history(msg: Message):
    history = await db.get_history(msg.from_user.id, limit=5)
    if not history:
        await msg.answer("📭 История пуста — отправьте фото для анализа.")
        return

    text = "*📋 Последние анализы:*\n\n"
    for i, h in enumerate(history, 1):
        from datetime import datetime
        dt = datetime.fromtimestamp(h["ts"]).strftime("%d.%m %H:%M")
        score = h["data"].get("overall_score", "—")
        rid   = h["result_id"]
        text += f"`{i}.` {dt} — Балл: *{score}/10*   `ID: {rid}`\n"

    await msg.answer(text)


# ─── Обработка фото ───────────────────────────────────────────────────────────

@dp.message(F.photo)
async def handle_photo(msg: Message):
    uid   = msg.from_user.id
    uname = msg.from_user.first_name or "пользователь"

    # Статус-сообщение
    status = await msg.answer(
        "⏳ *Анализирую лицо...*\n"
        "```\n"
        "🔍 Определение ориентиров    ...\n"
        "📐 Расчёт пропорций          ...\n"
        "🔄 Оценка симметрии          ...\n"
        "```"
    )

    photo_path = PHOTOS_DIR / f"{uid}_{msg.photo[-1].file_id[:12]}.jpg"

    try:
        # Скачать фото (наибольшее разрешение)
        file = await bot.get_file(msg.photo[-1].file_id)
        await bot.download_file(file.file_path, destination=str(photo_path))

        # Проверить кэш
        img_hash = FaceAnalyzer.image_hash(str(photo_path))
        results  = await db.get_by_hash(img_hash)

        if results:
            logger.info(f"Cache hit [{img_hash[:8]}] user={uid}")
        else:
            # Полный анализ
            results = await analyzer.analyze(str(photo_path))

            if results:
                await db.save(img_hash, results)

        # Удалить фото (приватность)
        if DELETE_AFTER_PROCESSING:
            photo_path.unlink(missing_ok=True)

        if not results:
            await status.edit_text(
                "❌ *Лицо не найдено*\n\n"
                "Возможные причины:\n"
                "• Лицо перекрыто или повёрнуто\n"
                "• Слишком тёмное / размытое фото\n"
                "• Сильный контровой свет\n\n"
                "Попробуйте другое фото 📸"
            )
            return

        # Сохранить в историю
        await db.add_to_history(uid, results["id"])

        # Сформировать ответ
        reply = _format_reply(results, uname)
        await status.edit_text(reply, reply_markup=kb_results(results["id"]))

    except Exception as e:
        logger.error(f"Error user={uid}: {e}", exc_info=True)
        photo_path.unlink(missing_ok=True)
        await status.edit_text(
            "❌ *Произошла ошибка*\n"
            "Попробуйте снова или выберите другое фото."
        )


def _format_reply(r: dict, name: str) -> str:
    """Текстовый отчёт для Telegram."""
    overall = r.get("overall_score", 0)
    cats    = r.get("categories", {})

    emoji = ("🏆" if overall >= 9 else "⭐" if overall >= 8
             else "👍" if overall >= 7 else "😐" if overall >= 6 else "💪")
    grade = ("Отлично" if overall >= 9 else "Хорошо" if overall >= 8
             else "Выше среднего" if overall >= 7
             else "Среднее" if overall >= 6 else "Есть потенциал")

    lines = [
        f"{emoji} *Анализ завершён, {name}!*\n",
        f"*Общий балл: {overall}/10* — {grade}\n",
        "─" * 28,
    ]

    icons = {"symmetry":    "🔄 Симметрия",
             "proportions": "📐 Пропорции",
             "dimorphism":  "⚥ Диморфизм",
             "angularity":  "🔲 Угловатость",
             "dynamics":    "🌿 Кожа"}

    for key, label in icons.items():
        cat = cats.get(key, {})
        score = cat.get("score", 0)
        bar = _mini_bar(score)
        lines.append(f"{label}: {bar} *{score}*")

    lines.append("─" * 28)
    lines.append(f"`ID: {r.get('id', '—')}`")
    lines.append("\n_Нажмите «Подробный анализ» для полного отчёта_")

    return "\n".join(lines)


def _mini_bar(score: float, width: int = 8) -> str:
    """Мини-полоска прогресса в тексте."""
    filled = round(score / 10 * width)
    return "█" * filled + "░" * (width - filled)


# ─── Callback handlers ────────────────────────────────────────────────────────

@dp.callback_query(F.data == "howto")
async def cb_howto(cb: types.CallbackQuery):
    await cb.message.answer(
        "📸 *Как сфотографироваться:*\n\n"
        "1. Встаньте лицом к камере\n"
        "2. Смотрите прямо в объектив\n"
        "3. Нейтральное выражение (рот закрыт)\n"
        "4. Уберите очки и волосы с лица\n"
        "5. Расстояние 50–80 см от камеры\n"
        "6. Равномерный свет спереди\n\n"
        "Готово? Просто отправьте фото в этот чат! 👆"
    )
    await cb.answer()


@dp.callback_query(F.data == "retry")
async def cb_retry(cb: types.CallbackQuery):
    await cb.message.answer(
        "📸 Отправьте новое фото для анализа."
    )
    await cb.answer()


@dp.callback_query(F.data == "history")
async def cb_history(cb: types.CallbackQuery):
    await cmd_history(cb.message)
    await cb.answer()


# ─── Запуск ───────────────────────────────────────────────────────────────────

async def main():
    logger.info("🚀 Запуск FaceHarmony Bot...")

    if not BOT_TOKEN:
        raise RuntimeError("❌ BOT_TOKEN не задан! Создайте .env файл")

    await db.init()
    await analyzer.init()

    # Запустить уборку старых записей
    await db.purge_old()

    logger.info("✅ Бот готов к работе")
    await dp.start_polling(bot, skip_updates=True)


if __name__ == "__main__":
    asyncio.run(main())
