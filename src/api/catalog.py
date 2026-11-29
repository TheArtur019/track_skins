from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.connection import get_db
from src.database.models import CatalogItem
from src.schemas.catalog import CatalogItemResponse


catalog_router = APIRouter()


@catalog_router.get("/popular", response_model=list[CatalogItemResponse])
async def get_popular_catalog(
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> list[CatalogItem]:
    """Вернуть популярные предметы каталога по рейтингу."""
    response.headers["Cache-Control"] = "public, max-age=86400"
    result = await session.execute(
        select(CatalogItem)
        .where(CatalogItem.popularity_rank.is_not(None))
        .order_by(CatalogItem.popularity_rank)
        .limit(300)
    )
    return list(result.scalars().all())
