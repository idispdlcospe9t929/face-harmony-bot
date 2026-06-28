"""
FaceHarmony Bot — Configuration
Все настройки хранятся здесь или в файле .env
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent

# ── Telegram ───────────────────────────────────────────────────────────────
BOT_TOKEN   = os.getenv("BOT_TOKEN", "")          # Обязательно!
WEBAPP_URL  = os.getenv("WEBAPP_URL", "")         # URL Mini App (ngrok / VPS)

# ── Web-сервер ─────────────────────────────────────────────────────────────
HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", 8080))

# ── Изображения ────────────────────────────────────────────────────────────
MAX_WIDTH  = 640
MAX_HEIGHT = 480
JPEG_QUALITY = 85
PHOTOS_DIR = BASE_DIR / "temp_photos"
DELETE_AFTER_PROCESSING = True       # Приватность: фото удаляются сразу

# ── База данных (SQLite, локально) ─────────────────────────────────────────
DB_PATH         = BASE_DIR / "face_harmony.db"
CACHE_TTL_HOURS = 48                 # Сколько хранить кэш результатов

# ── Анализ лица ────────────────────────────────────────────────────────────
# "mediapipe" (рекомендуется для Termux) | "openseeface" (экспериментально)
FACE_BACKEND    = os.getenv("FACE_BACKEND", "mediapipe")
MIN_FACE_PIXELS = 80                 # Минимальный размер лица (px)

# ── Метаданные ─────────────────────────────────────────────────────────────
APP_VERSION = "1.0.0"
APP_NAME    = "FaceHarmony"
