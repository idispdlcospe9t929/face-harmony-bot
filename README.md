# FaceHarmony Bot 👤

**Telegram Mini App** для анализа гармонии лица по **42 параметрам**.  
Работает полностью локально на Android через **Termux** — данные не покидают устройство.

---

## Возможности

| Категория | Кол-во метрик | Примеры |
|-----------|:---:|---------|
| 🔄 Симметрия | 8 | Асимметрия глаз, рта, носа, скул… |
| 📐 Пропорции (анфас) | 14 | fWHR, правило третей, кантальный наклон… |
| ⚥ Половой диморфизм | 4 | fWHR-порог, толщина бровей, тип взгляда |
| 🔲 Угловатость | 3 | Бигониальная ширина, угол челюсти |
| 🌿 Динамика кожи | 6 | Акне, птоз, мешки под глазами |
| **Итого** | **42** | |

---

## Быстрый старт (Termux)

### 1. Установка Termux
Скачайте **Termux** из [F-Droid](https://f-droid.org/packages/com.termux/) *(не из Play Market)*.

### 2. Клонирование и установка
```bash
# Установить git
pkg install git -y

# Клонировать проект
git clone https://github.com/your/face-harmony-bot
cd face-harmony-bot

# Запустить установку (5–15 минут)
bash setup_termux.sh
```

### 3. Настройка
```bash
# Открыть конфиг
nano .env
```

Заполните:
```env
BOT_TOKEN=1234567890:AABBccddEEff...   # от @BotFather
WEBAPP_URL=https://abc.ngrok-free.app  # ваш HTTPS URL
```

### 4. Запуск HTTPS-туннеля (для Mini App)
```bash
bash start.sh --tunnel
# Скопируйте https URL в .env → WEBAPP_URL
```

### 5. Запуск бота
```bash
bash start.sh
```

---

## Архитектура

```
face-harmony-bot/
├── bot.py                  ← Telegram-бот (aiogram 3.x)
├── server.py               ← Веб-сервер Mini App (FastAPI)
├── face_analyzer.py        ← Детектор ориентиров (MediaPipe)
├── metrics_calculator.py   ← 42 метрики гармонии
├── database.py             ← Локальный кэш (SQLite)
├── config.py               ← Конфигурация
├── miniapp/
│   └── index.html          ← Telegram Mini App (JS/CSS)
├── .env                    ← Ваши токены
├── setup_termux.sh         ← Скрипт установки
└── start.sh                ← Скрипт запуска
```

### Поток обработки фото

```
Telegram фото
     ↓
bot.py: скачать → хэш → проверить кэш
     ↓ (cache miss)
face_analyzer.py: MediaPipe → 468 ориентиров
     ↓
metrics_calculator.py: 42 метрики
     ↓
database.py: сохранить result_id
     ↓
bot.py: ответить + кнопка Mini App
     ↓
miniapp/index.html: визуализация
```

---

## Технические детали

### Требования к Termux
| Пакет | Назначение |
|-------|-----------|
| `python` | Интерпретатор |
| `libopencv` | Обработка изображений |
| `libjpeg-turbo` | Декодирование JPEG |
| `git` | Клонирование |

### Python-зависимости
| Библиотека | Версия | Назначение |
|-----------|--------|-----------|
| `aiogram` | 3.10 | Telegram Bot API |
| `mediapipe` | 0.10 | Детекция 468 ориентиров лица |
| `opencv-headless` | 4.9 | Предобработка изображений |
| `fastapi` + `uvicorn` | — | HTTP-сервер Mini App |
| `aiosqlite` | — | Локальный кэш результатов |
| `numpy` | 1.26 | Вычисления метрик |

### Производительность (тест на Snapdragon 665)
| Этап | Время |
|------|-------|
| Загрузка MediaPipe | ~2 сек (однократно) |
| Анализ фото 640×480 | 6–10 сек |
| Повторный запрос (кэш) | <0.1 сек |
| RAM в работе | ~180–250 МБ |

---

## Метрики — детали расчёта

### Симметрия
- **Асимметрия крыльев носа** — `|dist(tip→left_alar) - dist(tip→right_alar)| / avg × 100%`
- **Асимметрия глаз** — разница площадей `width × height` левого и правого глаза
- **Вертикальная асимметрия** — вертикальная разница Y-координат внутренних углов глаз (мм)

### Пропорции
- **fWHR** — `bizygomatic_width / (brow_to_mouth_height)`, идеал: 1.9–2.0
- **Золотое сечение рот/нос** — `mouth_width / nose_width`, идеал: φ = 1.618
- **Кантальный наклон** — угол линии внутренний→внешний кант глаза к горизонту

### Оценка (формула)
```python
score = 10 × exp(–k × asymmetry_percent)
```
Чем меньше асимметрия — тем выше балл. Коэффициент `k` различается по категориям *(глаза более чувствительны, чем виски)*.

---

## Команды бота

| Команда | Действие |
|---------|----------|
| `/start` | Главное меню + кнопка Mini App |
| `/help` | Справка и требования к фото |
| `/history` | Последние 5 анализов |
| *(отправить фото)* | Запустить анализ |

---

## Mini App — URL параметры

| Параметр | Описание |
|----------|----------|
| `?result=<id>` | Открыть сохранённый результат |
| `?demo=1` | Демо-режим без сервера |

---

## Приватность

- ✅ Фото удаляются **сразу** после анализа (`DELETE_AFTER_PROCESSING=True`)
- ✅ Все данные хранятся **локально** в `face_harmony.db`
- ✅ Нет внешних API кроме Telegram Bot API
- ✅ Кэш автоматически очищается через 48 часов

---

## Решение проблем

### MediaPipe не устанавливается
```bash
pip install mediapipe --extra-index-url https://google-coral.github.io/py-repo/
# или (для arm64):
pip install mediapipe-rpi4
```

### Ошибка OpenCV
```bash
pkg install python-opencv
# или:
pip install opencv-python-headless --no-deps
```

### Mini App не открывается
1. Проверьте `WEBAPP_URL` в `.env` — нужен **https://**
2. Проверьте туннель: `bash start.sh --status`
3. Запустите демо локально: `bash start.sh --demo`

### Низкая скорость
- Уменьшите разрешение: `MAX_WIDTH=320` в `config.py`
- Используйте кэш: повторные фото обрабатываются мгновенно

---

## Лицензия
MIT License — свободное использование и модификация.
