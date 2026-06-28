"""
FaceHarmony — Детектор ориентиров лица

Поддерживает два бэкенда:
• mediapipe   — рекомендуется для Termux (arm64, лёгкий)
• openseeface — экспериментально (требует отдельной установки)
"""
import asyncio
import hashlib
import logging
import uuid
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from config import (FACE_BACKEND, MAX_WIDTH, MAX_HEIGHT,
                    MIN_FACE_PIXELS, JPEG_QUALITY)
from metrics_calculator import MetricsCalculator

logger = logging.getLogger(__name__)


class FaceAnalyzer:
    """Главный класс анализа лица."""

    def __init__(self):
        self.backend = FACE_BACKEND
        self._mp_mesh = None
        self._initialized = False

    # ─── Инициализация ────────────────────────────────────────────────────────

    async def init(self):
        loop = asyncio.get_event_loop()
        try:
            await loop.run_in_executor(None, self._load_backend)
            self._initialized = True
            logger.info(f"✅ FaceAnalyzer готов [{self.backend}]")
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации [{self.backend}]: {e}")
            if self.backend != "mediapipe":
                logger.info("↩️  Переключение на MediaPipe...")
                self.backend = "mediapipe"
                await loop.run_in_executor(None, self._load_backend)
                self._initialized = True

    def _load_backend(self):
        if self.backend == "mediapipe":
            self._load_mediapipe()
        elif self.backend == "openseeface":
            self._load_openseeface()
        else:
            raise ValueError(f"Неизвестный бэкенд: {self.backend}")

    def _load_mediapipe(self):
        import mediapipe as mp
        self._mp_mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,      # +10 iris landmarks
            min_detection_confidence=0.5,
        )

    def _load_openseeface(self):
        """
        OpenSeeFace требует ручной установки:
          git clone https://github.com/emilianavt/OpenSeeFace
          pip install onnxruntime
        Здесь заглушка — реальная интеграция ниже.
        """
        raise NotImplementedError(
            "OpenSeeFace пока не интегрирован. "
            "Используйте FACE_BACKEND=mediapipe в .env"
        )

    # ─── Публичный API ────────────────────────────────────────────────────────

    async def analyze(self, image_path: str) -> Optional[dict]:
        """Полный анализ изображения. Возвращает None если лицо не найдено."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._analyze_sync, image_path)

    # ─── Синхронный пайплайн ─────────────────────────────────────────────────

    def _analyze_sync(self, image_path: str) -> Optional[dict]:
        try:
            img = self._load_image(image_path)
            if img is None:
                return None

            landmarks = self._detect_landmarks(img)
            if landmarks is None:
                logger.warning("Лицо не обнаружено")
                return None

            # Нужно минимум 468 точек
            if len(landmarks) < 400:
                logger.warning(f"Мало ориентиров: {len(landmarks)}")
                return None

            calc = MetricsCalculator(landmarks, img.shape)
            results = calc.calculate_all()
            results["id"]       = uuid.uuid4().hex[:10]
            results["img_size"] = img.shape[:2]

            logger.info(
                f"✅ Анализ завершён | ID={results['id']} "
                f"| Score={results['overall_score']}"
            )
            return results

        except Exception as e:
            logger.error(f"Ошибка анализа: {e}", exc_info=True)
            return None

    # ─── Загрузка и предобработка ─────────────────────────────────────────────

    def _load_image(self, image_path: str) -> Optional[np.ndarray]:
        img = cv2.imread(image_path)
        if img is None:
            logger.error(f"Не удалось загрузить: {image_path}")
            return None

        # Поворот по EXIF (важно для фото с телефона)
        img = self._fix_orientation(img, image_path)

        # BGR → RGB
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        # Ресайз для скорости
        h, w = img.shape[:2]
        if w > MAX_WIDTH or h > MAX_HEIGHT:
            scale = min(MAX_WIDTH / w, MAX_HEIGHT / h)
            img = cv2.resize(img,
                             (int(w * scale), int(h * scale)),
                             interpolation=cv2.INTER_LANCZOS4)

        # Проверка минимального размера лица (грубая оценка)
        mh, mw = img.shape[:2]
        if mw < MIN_FACE_PIXELS or mh < MIN_FACE_PIXELS:
            logger.warning("Изображение слишком маленькое")
            return None

        return img

    @staticmethod
    def _fix_orientation(img: np.ndarray, path: str) -> np.ndarray:
        """Коррекция ориентации по EXIF."""
        try:
            from PIL import Image
            import io
            pil = Image.open(path)
            exif = pil._getexif()
            if exif:
                orientation = exif.get(274, 1)  # Tag 274 = Orientation
                ops = {
                    3: lambda i: cv2.rotate(i, cv2.ROTATE_180),
                    6: lambda i: cv2.rotate(i, cv2.ROTATE_90_CLOCKWISE),
                    8: lambda i: cv2.rotate(i, cv2.ROTATE_90_COUNTERCLOCKWISE),
                }
                if orientation in ops:
                    img = ops[orientation](img)
        except Exception:
            pass
        return img

    # ─── Детекция ориентиров ─────────────────────────────────────────────────

    def _detect_landmarks(self, image: np.ndarray) -> Optional[np.ndarray]:
        if self.backend == "mediapipe":
            return self._landmarks_mediapipe(image)
        return None

    def _landmarks_mediapipe(self, image: np.ndarray) -> Optional[np.ndarray]:
        h, w = image.shape[:2]
        result = self._mp_mesh.process(image)

        if not result.multi_face_landmarks:
            return None

        face = result.multi_face_landmarks[0]
        lm = np.array([
            [lm.x * w, lm.y * h, lm.z * w]
            for lm in face.landmark
        ], dtype=np.float32)

        return lm

    # ─── Утилиты ─────────────────────────────────────────────────────────────

    @staticmethod
    def image_hash(path: str) -> str:
        """MD5-хэш файла для кэширования."""
        h = hashlib.md5()
        with open(path, "rb") as f:
            h.update(f.read())
        return h.hexdigest()

    @staticmethod
    def optimize_image(src: str, dst: str,
                       max_w: int = MAX_WIDTH,
                       max_h: int = MAX_HEIGHT) -> str:
        """Сохраняет оптимизированную копию. Возвращает путь к dst."""
        img = cv2.imread(src)
        h, w = img.shape[:2]
        if w > max_w or h > max_h:
            s   = min(max_w / w, max_h / h)
            img = cv2.resize(img, (int(w*s), int(h*s)),
                             interpolation=cv2.INTER_LANCZOS4)
        cv2.imwrite(dst, img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        return dst
