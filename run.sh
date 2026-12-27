#!/usr/bin/env bash
# =============================================================================
# trackskins — запуск в Docker (macOS и Linux).
#
#   ./run.sh                 # собрать образ и запустить PostgreSQL + приложение
#   ./run.sh up -d           # запустить в фоне
#   ./run.sh logs -f app     # смотреть логи приложения
#   ./run.sh down            # остановить контейнеры
#   ./run.sh down -v         # остановить и удалить данные PostgreSQL
#   PORT=9000 ./run.sh       # запустить на другом порту
#
# При первом запуске .env создаётся автоматически со случайными паролями.
# Миграции Alembic применяются при старте контейнера (MIGRATE=1 в compose.yaml).
#
# После старта:
#   сайт — http://127.0.0.1:8000/app/
#   API  — http://127.0.0.1:8000/docs
# =============================================================================

set -euo pipefail

cd "$(dirname "$0")"

# --- 1. Проверка Docker и Docker Compose ------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  cat >&2 <<'EOF'
Ошибка: Docker не установлен.

  macOS: установите Docker Desktop, OrbStack или Colima:
         https://docs.docker.com/desktop/setup/install/mac-install/
  Linux: установите Docker Engine и плагин Docker Compose:
         https://docs.docker.com/engine/install/
EOF
  exit 1
fi

if docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE=(docker-compose)
else
  cat >&2 <<'EOF'
Ошибка: не найден Docker Compose (ни `docker compose`, ни `docker-compose`).

  macOS: переустановите/обновите Docker Desktop, OrbStack или Colima.
  Linux: установите пакет docker-compose-plugin:
         https://docs.docker.com/compose/install/linux/
EOF
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  cat >&2 <<'EOF'
Ошибка: Docker daemon недоступен.

EOF
  case "$(uname -s)" in
    Darwin)
      cat >&2 <<'EOF'
  macOS: запустите Docker Desktop, OrbStack или Colima (`colima start`)
         и дождитесь, пока Docker перейдёт в состояние Running.
EOF
      ;;
    Linux)
      cat >&2 <<'EOF'
  Linux: запустите службу Docker:
         sudo systemctl start docker
         Если нет прав на доступ к Docker без sudo, добавьте пользователя
         в группу docker: sudo usermod -aG docker "$USER"
         (после этого нужно перезайти в систему).
EOF
      ;;
    *)
      echo "  Запустите Docker и повторите попытку." >&2
      ;;
  esac
  exit 1
fi

# --- 2. Вспомогательные функции ---------------------------------------------
random_hex() {
  local bytes="${1:-24}"
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex "$bytes"
  else
    od -An -tx1 -N "$bytes" /dev/urandom | tr -d '[:space:]'
  fi
}

env_value() {
  local key="$1"
  [ -f .env ] || return 0
  awk -v key="$key" '
    {
      line = $0
      sub(/\r$/, "", line)
      if (index(line, key "=") == 1) {
        print substr(line, length(key) + 2)
        exit
      }
    }
  ' .env
}

# --- 3. Конфигурация .env ---------------------------------------------------
if [ ! -f .env ]; then
  echo "→ .env не найден — создаю со случайными паролями…"
  DB_PASSWORD="$(random_hex 24)"
  APP_SECRET="$(random_hex 32)"
  cat > .env <<EOF
DATABASE_URL=postgresql+asyncpg://track_skins:${DB_PASSWORD}@localhost:5432/track_skins
POSTGRES_DB=track_skins
POSTGRES_USER=track_skins
POSTGRES_PASSWORD=${DB_PASSWORD}
SECRET_KEY=${APP_SECRET}
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
TG_BOT_TOKEN=
TG_BOT_USERNAME=
EOF
  chmod 600 .env 2>/dev/null || true
fi

if [ -z "$(env_value POSTGRES_PASSWORD)" ]; then
  cat >&2 <<'EOF'
Ошибка: в .env не задан POSTGRES_PASSWORD.

Укажите пароль базы данных в .env и повторите запуск либо удалите .env —
скрипт создаст новый файл со случайными значениями.
EOF
  exit 1
fi

PORT="${PORT:-$(env_value PORT)}"
PORT="${PORT:-8000}"
export PORT

# --- 4. Запуск Docker Compose ----------------------------------------------
if [ "$#" -eq 0 ]; then
  set -- up --build
fi

if [ "$1" = "up" ]; then
  echo ""
  echo "  Сайт:  http://127.0.0.1:${PORT}/app/"
  echo "  API:   http://127.0.0.1:${PORT}/docs"
  echo "  Остановка: ./run.sh down"
  echo ""
fi

exec "${COMPOSE[@]}" "$@"
