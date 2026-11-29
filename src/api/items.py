from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from datetime import datetime, timedelta, timezone
from src.database.connection import get_db
from src.api.dependencies import get_current_user, get_http_client
from src.database.models import User, Item, PriceHistory, UserItem, UserItemMarket
from src.schemas.items import (
    ItemMarketsUpdate,
    ItemTrackCreate,
    ItemTrackUpdate,
    MarketPriceResponse,
    UserItemResponse,
)
from sqlalchemy import select, delete, func
from sqlalchemy.orm import selectinload
import httpx
from src.services.prices import get_prices as price_service
import logging


logger = logging.getLogger(__name__)


items_router = APIRouter()


@items_router.post("/track", status_code=201)
async def track_item(item_data: ItemTrackCreate, current_user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    """Добавить предмет в отслеживание."""
    if len(item_data.markets) != len(set(item_data.markets)):
        raise HTTPException(422, detail="Площадки не должны повторяться")
    get_item = await session.execute(select(Item).where(Item.item_name==item_data.item_name))
    item = get_item.scalar_one_or_none()
    if item is None:
        item = Item(item_name=item_data.item_name)
        session.add(item)
        await session.flush()
        await session.refresh(item)
    check_item = await session.execute(select(UserItem).where(UserItem.user_id == current_user.id, UserItem.item_id == item.id))
    if check_item.scalar_one_or_none():
        raise HTTPException(400, detail="Этот скин уже отслеживается")
    if item.next_price_check_at is None:
        item.next_price_check_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    user_item = UserItem(user_id=current_user.id, item_id=item.id, target_price=item_data.target_price)
    session.add(user_item)
    await session.flush()
    session.add_all(
        UserItemMarket(user_id=current_user.id, item_id=item.id, source=source)
        for source in item_data.markets
    )
    await session.commit()
    logger.info("[User %s] добавил предмет [%s] в отслеживание", current_user.id, item_data.item_name)
    return UserItemResponse(
        item_id=item.id,
        item_name=item.item_name,
        target_price=user_item.target_price,
        last_notified_price=user_item.last_notified_price,
        created_at=user_item.created_at,
        markets=[str(source) for source in item_data.markets],
        )


@items_router.delete("/{item_id}", status_code=204)
async def delete_item(item_id: int, current_user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    """Перестать отслеживать предмет."""
    result = await session.execute(select(UserItem).where(UserItem.user_id==current_user.id, UserItem.item_id==item_id))
    user_item = result.scalar_one_or_none()
    if not user_item:
        raise HTTPException(404, detail="Скин не найден")
    await session.delete(user_item)
    await session.commit()
    logger.info("[User %s] удалил предмет [item_id: %s] из отслеживания", current_user.id, item_id)


@items_router.get("")
async def get_user_items(current_user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    """Получить предметы текущего пользователя."""
    get_items = await session.execute(select(UserItem).where(UserItem.user_id == current_user.id).options(selectinload(UserItem.item)))
    items = get_items.scalars().all()
    market_result = await session.execute(
        select(UserItemMarket).where(UserItemMarket.user_id == current_user.id)
    )
    markets_by_item: dict[int, list[str]] = {}
    for market in market_result.scalars().all():
        markets_by_item.setdefault(market.item_id, []).append(market.source)

    item_names = {ui.item_id: ui.item.item_name for ui in items}
    latest_prices_by_item: dict[int, list[MarketPriceResponse]] = {}
    prices_checked_at: dict[int, datetime] = {}
    item_ids = list(item_names)
    if item_ids:
        ranked_prices = (
            select(
                PriceHistory.item_id.label("item_id"),
                PriceHistory.source.label("source"),
                PriceHistory.price.label("price"),
                PriceHistory.item_url.label("item_url"),
                PriceHistory.recorded_at.label("recorded_at"),
                func.row_number()
                .over(
                    partition_by=(PriceHistory.item_id, PriceHistory.source),
                    order_by=(PriceHistory.recorded_at.desc(), PriceHistory.id.desc()),
                )
                .label("rank"),
            )
            .where(PriceHistory.item_id.in_(item_ids))
            .subquery()
        )
        history_result = await session.execute(
            select(ranked_prices).where(ranked_prices.c.rank == 1)
        )
        for price in history_result:
            latest_prices_by_item.setdefault(price.item_id, []).append(
                MarketPriceResponse(
                    source=price.source,
                    item_name=item_names[price.item_id],
                    price=price.price,
                    url=price.item_url,
                )
            )
            checked_at = prices_checked_at.get(price.item_id)
            if checked_at is None or price.recorded_at > checked_at:
                prices_checked_at[price.item_id] = price.recorded_at

    return [
        UserItemResponse(
            item_id=ui.item.id,
            item_name=ui.item.item_name,
            target_price=ui.target_price,
            last_notified_price=ui.last_notified_price,
            created_at=ui.created_at,
            markets=markets_by_item.get(ui.item_id, []),
            latest_prices=latest_prices_by_item.get(ui.item_id, []),
            prices_checked_at=prices_checked_at.get(ui.item_id),
        ) for ui in items
    ]


@items_router.patch("/{item_id}")
async def update_target_price(target_item: ItemTrackUpdate, item_id: int, current_user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    """Изменить желаемую цену."""
    user_item = await session.execute(select(UserItem).where(UserItem.item_id == item_id, UserItem.user_id == current_user.id).options(selectinload(UserItem.item)))
    result = user_item.scalar_one_or_none()
    if not result:
        raise HTTPException(404, detail="Предмет не найден")
    old_price = result.target_price
    result.target_price = target_item.target_price
    await session.commit()
    market_result = await session.execute(select(UserItemMarket.source).where(UserItemMarket.user_id == current_user.id, UserItemMarket.item_id == item_id))
    markets = list(market_result.scalars().all())
    logger.info("[User %s] изменил желаемую цену [%s -> %s] для предмета [item_id: %s]", current_user.id, old_price, result.target_price, item_id)
    return UserItemResponse(
        item_id=item_id,
        item_name=result.item.item_name,
        target_price=result.target_price,
        last_notified_price=result.last_notified_price,
        created_at=result.created_at,
        markets=markets
        )


@items_router.get("/{item_id}/prices")
async def get_prices(item_id: int, _current_user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db), client: httpx.AsyncClient = Depends(get_http_client)):
    """Получает цену предмета."""
    name_query = await session.execute(select(Item).where(Item.id == item_id))
    name = name_query.scalar_one_or_none()
    if not name:
        raise HTTPException(404, "Предмет не найден")
    prices = await price_service(name.item_name, client)
    if not prices:
        raise HTTPException(404, "Нет цен на площадках")
    return [MarketPriceResponse(**p.__dict__) for p in prices]


@items_router.patch("/{item_id}/markets")
async def update_markets(
    item_id: int,
    market_data: ItemMarketsUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    if len(market_data.markets) != len(set(market_data.markets)):
        raise HTTPException(422, detail="Площадки не должны повторяться")

    result = await session.execute(
        select(UserItem).where(
            UserItem.user_id == current_user.id,
            UserItem.item_id == item_id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(404, detail="Скин не найден")

    await session.execute(
        delete(UserItemMarket).where(
            UserItemMarket.user_id == current_user.id,
            UserItemMarket.item_id == item_id,
        )
    )
    session.add_all(
        UserItemMarket(
            user_id=current_user.id,
            item_id=item_id,
            source=source,
        )
        for source in market_data.markets
    )
    await session.commit()

    return {"item_id": item_id, "markets": market_data.markets}