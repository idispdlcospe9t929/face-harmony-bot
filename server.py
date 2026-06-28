"""
FaceHarmony — Web-сервер для Telegram Mini App (FastAPI + uvicorn)

Эндпоинты:
  GET  /              → Mini App (index.html)
  GET  /api/result/{id} → JSON с результатами анализа
  POST /api/analyze   → принять фото, запустить анализ (альтернатива боту)
"""
import logging
import mimetypes
from pathlib import Path

import aiofiles
import uvicorn
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse

from config import HOST, PORT, PHOTOS_DIR, DELETE_AFTER_PROCESSING
from database import Database
from face_analyzer import FaceAnalyzer

logger = logging.getLogger(__name__)

app      = FastAPI(title="FaceHarmony API", version="1.0.0")
db       = Database()
analyzer = FaceAnalyzer()

MINIAPP_DIR = Path(__file__).parent / "miniapp"

# ─── CORS (нужен для Telegram WebApp) ────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Startup ──────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    await db.init()
    await analyzer.init()
    PHOTOS_DIR.mkdir(exist_ok=True)
    logger.info(f"✅ Сервер запущен на {HOST}:{PORT}")


# ─── Статика / Mini App ───────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def serve_miniapp():
    """Отдаём Mini App HTML."""
    html_path = MINIAPP_DIR / "index.html"
    if not html_path.exists():
        raise HTTPException(404, "Mini App не найден")
    async with aiofiles.open(html_path, encoding="utf-8") as f:
        return HTMLResponse(await f.read())


# ─── API ──────────────────────────────────────────────────────────────────────

@app.get("/api/result/{result_id}")
async def get_result(result_id: str):
    """Вернуть результат по ID (для Mini App)."""
    data = await db.get_by_id(result_id)
    if not data:
        raise HTTPException(404, "Результат не найден или устарел")
    return JSONResponse(data)


@app.post("/api/analyze")
async def analyze_photo(file: UploadFile = File(...)):
    """
    Прямой анализ фото через API (без бота).
    Принимает JPEG/PNG, возвращает JSON с метриками.
    """
    if not file.content_type.startswith("image/"):
        raise HTTPException(400, "Ожидается файл изображения")

    # Сохранить временно
    tmp_path = PHOTOS_DIR / f"api_{file.filename}"
    try:
        content = await file.read()
        async with aiofiles.open(tmp_path, "wb") as f:
            await f.write(content)

        # Кэш по хэшу
        img_hash = FaceAnalyzer.image_hash(str(tmp_path))
        cached   = await db.get_by_hash(img_hash)
        if cached:
            return JSONResponse(cached)

        # Анализ
        results = await analyzer.analyze(str(tmp_path))
        if not results:
            raise HTTPException(422, "Лицо не обнаружено на фото")

        await db.save(img_hash, results)
        return JSONResponse(results)

    finally:
        if DELETE_AFTER_PROCESSING:
            tmp_path.unlink(missing_ok=True)


@app.get("/api/health")
async def health():
    return {"status": "ok", "backend": analyzer.backend}


# ─── Запуск ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )
    uvicorn.run("server:app", host=HOST, port=PORT, reload=False)
