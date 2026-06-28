#!/data/data/com.termux/files/usr/bin/bash
# ══════════════════════════════════════════════════════════════════════════
#  FaceHarmony Bot — Скрипт запуска
#  Использование:
#    bash start.sh          — запустить всё
#    bash start.sh --bot    — только бот
#    bash start.sh --server — только веб-сервер
#    bash start.sh --tunnel — запустить ngrok/cloudflared туннель
#    bash start.sh --demo   — открыть демо-страницу в браузере
#    bash start.sh --stop   — остановить все процессы
#    bash start.sh --status — проверить статус
# ══════════════════════════════════════════════════════════════════════════

set -e
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'
BOLD='\033[1m'; NC='\033[0m'
ok(){ echo -e "${GREEN}[✓]${NC} $1"; }
info(){ echo -e "${YELLOW}[→]${NC} $1"; }
err(){ echo -e "${RED}[✗]${NC} $1"; }

# Загрузить .env
if [ -f ".env" ]; then
  export $(grep -v '^#' .env | xargs) 2>/dev/null || true
else
  err ".env не найден. Запустите: bash setup_termux.sh"
  exit 1
fi

check_env(){
  if [ -z "$BOT_TOKEN" ]; then
    err "BOT_TOKEN не задан в .env"
    exit 1
  fi
  if [ -z "$WEBAPP_URL" ]; then
    info "WEBAPP_URL не задан — Mini App будет недоступен"
  fi
}

kill_port(){
  local port=${1:-8080}
  lsof -ti :"$port" | xargs -r kill -9 2>/dev/null || true
}

# ─── Команды ─────────────────────────────────────────────────────────────────

case "${1:-all}" in

  --stop)
    info "Остановка всех процессов..."
    pkill -f "bot.py"    2>/dev/null || true
    pkill -f "server.py" 2>/dev/null || true
    pkill -f "uvicorn"   2>/dev/null || true
    pkill -f "ngrok"     2>/dev/null || true
    kill_port "${PORT:-8080}"
    ok "Все процессы остановлены"
    ;;

  --status)
    echo -e "${BOLD}Статус процессов:${NC}"
    pgrep -fl "bot.py"    && ok "Бот запущен"    || err "Бот не запущен"
    pgrep -fl "server.py" && ok "Сервер запущен" || err "Сервер не запущен"
    pgrep -fl "ngrok"     && ok "Туннель активен" || info "Туннель не запущен"
    ;;

  --demo)
    info "Открываем демо-страницу..."
    PORT=${PORT:-8080}
    # Запускаем сервер если не запущен
    if ! pgrep -f "server.py" >/dev/null; then
      python server.py &
      sleep 2
    fi
    termux-open-url "http://localhost:${PORT}/?demo=1" 2>/dev/null || \
      info "Откройте в браузере: http://localhost:${PORT}/?demo=1"
    ;;

  --tunnel)
    if command -v ngrok &>/dev/null; then
      info "Запуск ngrok на порту ${PORT:-8080}..."
      ngrok http "${PORT:-8080}" &
      sleep 3
      # Получить URL
      NGROK_URL=$(curl -s http://localhost:4040/api/tunnels 2>/dev/null | \
        python -c "import sys,json; d=json.load(sys.stdin); \
        print(d['tunnels'][0]['public_url'])" 2>/dev/null || echo "")
      if [ -n "$NGROK_URL" ]; then
        ok "Туннель: $NGROK_URL"
        info "Добавьте в .env: WEBAPP_URL=$NGROK_URL"
      else
        info "Откройте http://localhost:4040 для просмотра URL"
      fi
    elif command -v cloudflared &>/dev/null; then
      info "Запуск cloudflared на порту ${PORT:-8080}..."
      cloudflared tunnel --url "http://localhost:${PORT:-8080}" &
      ok "Cloudflare Tunnel запущен — URL появится выше"
    else
      err "Ни ngrok, ни cloudflared не установлены"
      info "Запустите: bash setup_termux.sh"
    fi
    ;;

  --server)
    info "Запуск веб-сервера..."
    kill_port "${PORT:-8080}"
    python server.py
    ;;

  --bot)
    check_env
    info "Запуск Telegram бота..."
    python bot.py
    ;;

  all|--all|"")
    check_env
    PORT=${PORT:-8080}

    # Убиваем старые процессы
    bash "$0" --stop 2>/dev/null || true
    sleep 1

    # Проверяем tmux
    if command -v tmux &>/dev/null; then
      info "Запуск в tmux-сессиях..."

      tmux new-session  -d -s fh_server "python server.py; bash"
      sleep 1
      tmux new-session  -d -s fh_bot    "python bot.py;    bash"

      ok "Сервер запущен  → tmux attach -t fh_server"
      ok "Бот запущен     → tmux attach -t fh_bot"
      echo ""
      info "Логи: tmux attach -t fh_server | tmux attach -t fh_bot"
      info "Стоп: bash start.sh --stop"

    else
      # Без tmux — запускаем сервер в фоне, бот на переднем плане
      info "tmux не найден (pkg install tmux рекомендуется)"
      info "Запуск сервера в фоне..."
      python server.py &
      SERVER_PID=$!
      sleep 2

      ok "Сервер запущен (PID=$SERVER_PID, порт=$PORT)"
      info "Запуск бота..."
      python bot.py

      # При выходе убиваем сервер
      kill $SERVER_PID 2>/dev/null || true
    fi
    ;;

  --help|-h)
    echo -e "${BOLD}FaceHarmony Bot — Управление${NC}"
    echo ""
    echo "  bash start.sh              Запустить бота и сервер"
    echo "  bash start.sh --bot        Только бот"
    echo "  bash start.sh --server     Только веб-сервер"
    echo "  bash start.sh --tunnel     Запустить HTTPS туннель"
    echo "  bash start.sh --demo       Открыть демо в браузере"
    echo "  bash start.sh --stop       Остановить всё"
    echo "  bash start.sh --status     Проверить статус"
    echo "  bash start.sh --help       Эта справка"
    ;;

  *)
    err "Неизвестная команда: $1"
    bash "$0" --help
    ;;
esac
