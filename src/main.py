from fastapi import FastAPI
from src.api.auth import auth_router
from src.api.items import items_router
from contextlib import asynccontextmanager
from src.logger import setup_logging
import httpx
import asyncio

from src.services.price_worker import worker_loop

from aiogram import Bot, Dispatcher
from src.telegram_bot import router
from src.config import settings


setup_logging()

dp = Dispatcher()
dp.include_router(router)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient()  # старт
    bot = Bot(settings.TG_BOT_TOKEN)
    telegram_task = asyncio.create_task(dp.start_polling(bot))
    worker_task = asyncio.create_task(worker_loop(bot, app.state.http_client))
    try:
        yield
    finally:
        worker_task.cancel()
        telegram_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass
        try:
            await telegram_task
        except asyncio.CancelledError:
            pass
        await app.state.http_client.aclose()          # стоп

app = FastAPI(lifespan=lifespan)

app.include_router(auth_router, prefix="/auth")
app.include_router(items_router, prefix="/items")

@app.get("/")
def root():
    return {"status": "ok"}