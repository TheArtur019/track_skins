FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    SECRET_KEY=dev-only-secret-change-me-0123456789abcdef \
    ALGORITHM=HS256 \
    ACCESS_TOKEN_EXPIRE_MINUTES=1440

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt aiosqlite

COPY . .

RUN mkdir -p /app/data
VOLUME ["/app/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl --fail http://127.0.0.1:${PORT}/health || exit 1

CMD ["sh", "-c", "if [ \"${MIGRATE:-0}\" = \"1\" ]; then alembic upgrade head; fi; exec python -m uvicorn src.main:app --host \"${HOST}\" --port \"${PORT}\""]