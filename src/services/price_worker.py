import logging
from datetime import datetime, timedelta, timezone
import asyncio
from urllib.parse import quote

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import httpx
from sqlalchemy import or_, select, update
from sqlalchemy.orm import selectinload

from src.database.connection import async_session_maker
from src.database.models import Item, PriceHistory, UserItem, UserItemMarket
from src.parsers.base import MarketPrice
from src.services.prices import get_prices


logger = logging.getLogger(__name__)


async def worker(bot: Bot, client: httpx.AsyncClient) -> None:
    async with async_session_maker() as session:
        now = datetime.now(timezone.utc)
        stmt = select(Item.id, Item.item_name).where(
            or_(Item.next_price_check_at.is_(None), Item.next_price_check_at <= now),
            Item.users_tracking.any(),
        )
        due_items = (await session.execute(stmt)).all()

    for item_id, item_name in due_items:
        prices = await get_prices(item_name=item_name, client=client)
        next_check = datetime.now(timezone.utc) + timedelta(minutes=5)
        notifications: list[tuple[int, int, MarketPrice]] = []

        async with async_session_maker() as session:
            subscribers = await session.execute(
                select(UserItem)
                .where(UserItem.item_id == item_id)
                .options(selectinload(UserItem.user))
            )
            subscriptions = subscribers.scalars().all()

            market_result = await session.execute(
                select(UserItemMarket.user_id, UserItemMarket.source).where(
                    UserItemMarket.item_id == item_id
                )
            )
            markets_by_user: dict[int, set[str]] = {}
            for user_id, source in market_result.all():
                markets_by_user.setdefault(user_id, set()).add(source)

            for subscription in subscriptions:
                telegram_id = subscription.user.tg_id
                if telegram_id is None:
                    continue

                selected_prices = [
                    price
                    for price in prices
                    if price.source in markets_by_user.get(subscription.user_id, set())
                ]
                if not selected_prices:
                    continue

                best_price = min(selected_prices, key=lambda price: price.price)
                if (
                    best_price.price <= subscription.target_price
                    and subscription.last_notified_price != best_price.price
                ):
                    notifications.append(
                        (subscription.user_id, telegram_id, best_price)
                    )

            session.add_all(
                [
                    PriceHistory(
                        item_id=item_id,
                        source=price.source,
                        price=price.price,
                        item_url=price.url,
                    )
                    for price in prices
                ]
            )
            await session.execute(
                update(Item)
                .where(Item.id == item_id)
                .values(next_price_check_at=next_check)
            )
            await session.commit()

        logger.info(
            "Опрос цен завершён для [%s], источников: %s",
            item_name,
            len(prices),
        )

        for user_id, telegram_id, best_price in notifications:
            button_url = quote(best_price.url, safe=":/?&=%")
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="КУПИТЬ", url=button_url)],
                    [
                        InlineKeyboardButton(
                            text="Перестать отслеживать",
                            callback_data=f"stop_tracking:{item_id}",
                        )
                    ],
                ]
            )
            await bot.send_message(
                telegram_id,
                f"Цена на {item_name} достигла {best_price.price} USD "
                f"на площадке {best_price.source}",
                reply_markup=keyboard,
            )

            async with async_session_maker() as session:
                await session.execute(
                    update(UserItem)
                    .where(
                        UserItem.user_id == user_id,
                        UserItem.item_id == item_id,
                    )
                    .values(last_notified_price=best_price.price)
                )
                await session.commit()



async def worker_loop(bot: Bot, client: httpx.AsyncClient):
    while True:
        try:
            await worker(bot, client)
        except Exception:
            logger.exception("Ошибка воркера")
        await asyncio.sleep(30)