"""
FaceHarmony — Локальная БД (SQLite через aiosqlite)

Хранит:
  • Кэш результатов анализа по хэшу изображения
  • Историю сессий пользователя (user_id → результаты)
Данные не уходят на внешние серверы.
"""
import json
import logging
import time
from typing import Optional

import aiosqlite

from config import DB_PATH, CACHE_TTL_HOURS

logger = logging.getLogger(__name__)


class Database:

    async def init(self):
        """Создать таблицы если не существуют."""
        async with aiosqlite.connect(DB_PATH) as db:
            await db.executescript("""
                CREATE TABLE IF NOT EXISTS result_cache (
                    img_hash   TEXT PRIMARY KEY,
                    result_id  TEXT NOT NULL,
                    data       TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS user_history (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id    INTEGER NOT NULL,
                    result_id  TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_user_history_uid
                    ON user_history (user_id);

                CREATE INDEX IF NOT EXISTS idx_result_cache_rid
                    ON result_cache (result_id);
            """)
            await db.commit()
        logger.info("✅ База данных инициализирована")

    # ─── Кэш результатов ──────────────────────────────────────────────────────

    async def get_by_hash(self, img_hash: str) -> Optional[dict]:
        """Получить результат по хэшу изображения (если не устарел)."""
        ttl = CACHE_TTL_HOURS * 3600
        cutoff = int(time.time()) - ttl

        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT data FROM result_cache "
                "WHERE img_hash=? AND created_at>?",
                (img_hash, cutoff)
            ) as cur:
                row = await cur.fetchone()

        if row:
            logger.debug(f"Cache hit: {img_hash[:8]}")
            return json.loads(row[0])
        return None

    async def get_by_id(self, result_id: str) -> Optional[dict]:
        """Получить результат по result_id (для Mini App)."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT data FROM result_cache WHERE result_id=?",
                (result_id,)
            ) as cur:
                row = await cur.fetchone()
        return json.loads(row[0]) if row else None

    async def save(self, img_hash: str, data: dict):
        """Сохранить результат анализа."""
        result_id = data.get("id", "unknown")
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT OR REPLACE INTO result_cache
                   (img_hash, result_id, data, created_at)
                   VALUES (?, ?, ?, ?)""",
                (img_hash, result_id, json.dumps(data, ensure_ascii=False),
                 int(time.time()))
            )
            await db.commit()

    # ─── История пользователя ─────────────────────────────────────────────────

    async def add_to_history(self, user_id: int, result_id: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "INSERT INTO user_history (user_id, result_id, created_at) "
                "VALUES (?, ?, ?)",
                (user_id, result_id, int(time.time()))
            )
            await db.commit()

    async def get_history(self, user_id: int, limit: int = 10) -> list[dict]:
        """Последние результаты пользователя."""
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                """SELECT rc.result_id, rc.data, rc.created_at
                   FROM user_history uh
                   JOIN result_cache rc ON rc.result_id = uh.result_id
                   WHERE uh.user_id = ?
                   ORDER BY uh.created_at DESC
                   LIMIT ?""",
                (user_id, limit)
            ) as cur:
                rows = await cur.fetchall()

        return [
            {"result_id": r[0], "data": json.loads(r[1]), "ts": r[2]}
            for r in rows
        ]

    # ─── Уборка ───────────────────────────────────────────────────────────────

    async def purge_old(self):
        """Удалить устаревшие записи."""
        cutoff = int(time.time()) - CACHE_TTL_HOURS * 3600
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "DELETE FROM result_cache WHERE created_at < ?", (cutoff,))
            await db.execute(
                "DELETE FROM user_history WHERE created_at < ?", (cutoff * 4,))
            await db.commit()
        logger.info("🧹 Устаревшие записи удалены")
