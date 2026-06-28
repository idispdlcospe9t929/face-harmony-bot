#!/data/data/com.termux/files/usr/bin/bash
# ══════════════════════════════════════════════════════════════════════════
#  FaceHarmony Bot — Установка в Termux (Android)
#  Запуск:  bash setup_termux.sh
# ══════════════════════════════════════════════════════════════════════════

set -e
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; BOLD='\033[1m'; NC='\033[0m'

banner(){
  echo -e "${BLUE}${BOLD}"
  echo "  ╔═══════════════════════════════════════╗"
  echo "  ║    FaceHarmony Bot Setup (Termux)     ║"
  echo "  ╚═══════════════════════════════════════╝"
  echo -e "${NC}"
}

step(){ echo -e "\n${GREEN}[✓]${NC} ${BOLD}$1${NC}"; }
info(){ echo -e "  ${YELLOW}→${NC} $1"; }
warn(){ echo -e "  ${RED}⚠${NC}  $1"; }

banner

# ─── 1. Системные пакеты ─────────────────────────────────────────────────────
step "Обновление пакетов Termux"
pkg update -y && pkg upgrade -y 2>/dev/null || true

step "Установка системных зависимостей"
pkg install -y \
  python \
  python-pip \
  libopencv \
  libjpeg-turbo \
  libpng \
  git \
  curl \
  wget \
  openssl \
  2>/dev/null || warn "Некоторые пакеты уже установлены — продолжаем"

# ─── 2. Python зависимости ────────────────────────────────────────────────────
step "Установка Python-библиотек"

info "Обновление pip..."
pip install --upgrade pip setuptools wheel --quiet

info "Установка основных библиотек..."
pip install --quiet \
  "aiogram==3.10.0" \
  "fastapi==0.111.0" \
  "uvicorn[standard]==0.30.1" \
  "aiofiles==23.2.1" \
  "aiosqlite==0.20.0" \
  "python-dotenv==1.0.1" \
  "Pillow==10.3.0" \
  "numpy==1.26.4"

info "Установка OpenCV (headless для экономии ресурсов)..."
pip install --quiet "opencv-python-headless==4.9.0.80" || \
  pip install --quiet "opencv-python" || \
  warn "OpenCV недоступен — попробуйте: pkg install python-opencv"

info "Установка MediaPipe..."
# MediaPipe требует специальный wheel для arm64
PY_VER=$(python -c "import sys; print(f'{sys.version_info.major}{sys.version_info.minor}')")
ARCH=$(uname -m)

if [[ "$ARCH" == "aarch64" ]]; then
  info "Архитектура: arm64 — ищем совместимый wheel..."
  pip install --quiet mediapipe || {
    warn "Стандартный mediapipe недоступен. Пробуем альтернативу..."
    pip install --quiet "mediapipe-rpi4" 2>/dev/null || \
    pip install --quiet "mediapipe==0.10.9" 2>/dev/null || \
    warn "MediaPipe не установлен. Проект запустится в режиме без анализа."
  }
else
  pip install --quiet "mediapipe==0.10.14" || warn "MediaPipe не установлен"
fi

# ─── 3. .env файл ────────────────────────────────────────────────────────────
step "Настройка окружения"

if [ ! -f ".env" ]; then
  cp .env.example .env 2>/dev/null || cat > .env << 'EOF'
# ── FaceHarmony Bot — Конфигурация ──────────────────────────────────────
# Получите токен у @BotFather в Telegram
BOT_TOKEN=

# URL Mini App (нужен HTTPS, используйте ngrok / cloudflared)
# Пример: WEBAPP_URL=https://abc123.ngrok-free.app
WEBAPP_URL=

# Бэкенд анализа
FACE_BACKEND=mediapipe

# Порт веб-сервера
PORT=8080
EOF
  echo -e "\n${YELLOW}  ⚠  Заполните .env файл:${NC}"
  info "nano .env"
  info "Впишите BOT_TOKEN и WEBAPP_URL"
else
  info ".env уже существует — пропускаем"
fi

# ─── 4. Директории ───────────────────────────────────────────────────────────
step "Создание директорий"
mkdir -p temp_photos
info "temp_photos/ — временное хранилище фото (авто-удаление)"

# ─── 5. ngrok / Cloudflare Tunnel ────────────────────────────────────────────
step "Настройка публичного HTTPS-туннеля"
echo -e "  Для Mini App нужен HTTPS. Выберите вариант:"
echo -e "  ${BOLD}A)${NC} ngrok (быстро, бесплатно с лимитами)"
echo -e "  ${BOLD}B)${NC} cloudflared (Cloudflare Tunnel, без лимитов)"
echo -e "  ${BOLD}C)${NC} Пропустить (настрою позже)"

read -rp "  Ваш выбор [A/B/C]: " tunnel_choice
case "${tunnel_choice^^}" in
  A)
    info "Установка ngrok..."
    if ! command -v ngrok &>/dev/null; then
      curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc | \
        gpg --dearmor -o /data/data/com.termux/files/usr/share/keyrings/ngrok.gpg 2>/dev/null || true
      pkg install -y wget 2>/dev/null || true
      wget -q "https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-arm64.tgz" -O /tmp/ngrok.tgz
      tar xf /tmp/ngrok.tgz -C "$PREFIX/bin/" 2>/dev/null || true
      rm -f /tmp/ngrok.tgz
    fi
    info "ngrok установлен. Запуск: ngrok http 8080"
    info "Затем скопируйте https URL в .env → WEBAPP_URL"
    ;;
  B)
    info "Установка cloudflared..."
    wget -q "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64" \
      -O "$PREFIX/bin/cloudflared" 2>/dev/null || \
    curl -sL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64" \
      -o "$PREFIX/bin/cloudflared"
    chmod +x "$PREFIX/bin/cloudflared" 2>/dev/null || true
    info "Запуск: cloudflared tunnel --url http://localhost:8080"
    ;;
  *)
    info "Пропускаем — не забудьте настроить HTTPS туннель позже"
    ;;
esac

# ─── 6. Права на скрипты ─────────────────────────────────────────────────────
step "Подготовка скриптов запуска"
chmod +x start.sh 2>/dev/null || true
chmod +x start_bot.sh 2>/dev/null || true

# ─── 7. Финал ────────────────────────────────────────────────────────────────
echo -e "\n${GREEN}${BOLD}══════════════════════════════════════════${NC}"
echo -e "${GREEN}${BOLD}  Установка завершена! ✅${NC}"
echo -e "${GREEN}${BOLD}══════════════════════════════════════════${NC}"
echo ""
echo -e "  ${BOLD}Следующие шаги:${NC}"
echo -e "  1. ${YELLOW}nano .env${NC}            — вписать BOT_TOKEN и WEBAPP_URL"
echo -e "  2. ${YELLOW}bash start.sh${NC}        — запустить бота и сервер"
echo ""
echo -e "  ${BOLD}Помощь:${NC} bash start.sh --help"
echo ""
