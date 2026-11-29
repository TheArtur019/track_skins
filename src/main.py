from contextlib import asynccontextmanager
from pathlib import Path

import asyncio
import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.api.auth import auth_router
from src.api.catalog import catalog_router
from src.api.items import items_router
from src.logger import setup_logging
from src.services.price_worker import worker_loop

from aiogram import Bot, Dispatcher
from src.telegram_bot import router
from src.config import settings


setup_logging()

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

dp = Dispatcher()
dp.include_router(router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient()  # старт

    # Бот и воркер цен запускаются только при заданном токене.
    # Это позволяет локально открыть сайт и API без Telegram-бота.
    bot = Bot(settings.TG_BOT_TOKEN) if settings.TG_BOT_TOKEN else None
    telegram_task: asyncio.Task | None = None
    worker_task: asyncio.Task | None = None

    if bot is not None:
        telegram_task = asyncio.create_task(dp.start_polling(bot))
        worker_task = asyncio.create_task(worker_loop(bot, app.state.http_client))

    try:
        yield
    finally:
        for task in (worker_task, telegram_task):
            if task is None:
                continue
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        await app.state.http_client.aclose()  # стоп


app = FastAPI(lifespan=lifespan)

# Фронтенд можно открыть и отдельным статическим сервером (см. frontend/README.md).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/auth", tags=['Аутентификация'])
app.include_router(items_router, prefix="/items", tags=['Предметы'])
app.include_router(catalog_router, prefix="/catalog", tags=['Каталог предметов'])


# Собранный SPA без сборки: /app/ (index.html + styles.css + app.js).
if FRONTEND_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


@app.get("/")
def root():
    return {"status": "ok"}


@app.get("/health")
def health():
    return {"status": "ok"}
