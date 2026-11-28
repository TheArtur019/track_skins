#!/usr/bin/env bash
# =============================================================================
# trackskins — локальный запуск.
#
#   ./run.sh                 # демо-режим на SQLite (dev-visual.db)
#   ./run.sh                 # если есть .env — конфигурация берётся из него
#   MIGRATE=1 ./run.sh       # перед стартом: alembic upgrade head (PostgreSQL)
#   PORT=9000 ./run.sh       # другой порт
#
# После старта:
#   сайт — http://127.0.0.1:8000/app/
#   API  — http://127.0.0.1:8000/docs
# =============================================================================

set -euo pipefail
cd "$(dirname "$0")"

PYTHON=".venv/bin/python"

# --- 1. Виртуальное окружение и зависимости ---------------------------------
if [ ! -x "$PYTHON" ]; then
  echo "→ Создаю .venv и устанавливаю зависимости (первый запуск)…"
  python3 -m venv .venv
  "$PYTHON" -m pip install --upgrade pip
  "$PYTHON" -m pip install -r requirements.txt
  "$PYTHON" -m pip install aiosqlite
fi

# --- 2. Конфигурация --------------------------------------------------------
if [ -f ".env" ]; then
  echo "→ Конфигурация: .env"
else
  echo "→ Конфигурация: демо-режим SQLite (dev-visual.db)"
  echo "  Для PostgreSQL создайте .env по образцу .env.example"
  export DATABASE_URL="${DATABASE_URL:-sqlite+aiosqlite:///./dev-visual.db}"
  export SECRET_KEY="${SECRET_KEY:-dev-only-secret-change-me-0123456789abcdef}"
  export ALGORITHM="${ALGORITHM:-HS256}"
  export ACCESS_TOKEN_EXPIRE_MINUTES="${ACCESS_TOKEN_EXPIRE_MINUTES:-1440}"
  export TG_BOT_TOKEN="${TG_BOT_TOKEN:-}"
  export TG_BOT_USERNAME="${TG_BOT_USERNAME:-}"
fi

# --- 3. Миграции (PostgreSQL) ----------------------------------------------
if [ "${MIGRATE:-0}" = "1" ]; then
  echo "→ Применяю миграции: alembic upgrade head"
  "$PYTHON" -m alembic upgrade head
fi

# --- 4. Схема для SQLite ----------------------------------------------------
case "${DATABASE_URL:-}" in
  sqlite*)
    "$PYTHON" - <<'PY'
import asyncio
from src.database.models import Base
from src.database.connection import engine


async def main() -> None:
    # create_all идемпотентен: существующие таблицы не трогает.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


asyncio.run(main())
PY
    ;;
esac

# --- 5. Запуск --------------------------------------------------------------
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

echo ""
echo "  Сайт:  http://${HOST}:${PORT}/app/"
echo "  API:   http://${HOST}:${PORT}/docs"
echo ""

exec "$PYTHON" -m uvicorn src.main:app --host "$HOST" --port "$PORT"
