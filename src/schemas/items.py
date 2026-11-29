from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
MarketSource = Literal["steam", "csfloat", "lis_skins"]

# 1. Запрос на добавление скина в отслеживание
class ItemTrackCreate(BaseModel):
    item_name: str = Field(min_length=1, max_length=255, description="Точное название скина в Steam")
    target_price: Decimal = Field(gt=0, decimal_places=2, description="Желаемая цена в USD (строго > 0)")
    markets: list[MarketSource] = Field(
        default_factory=lambda: ["steam", "csfloat", "lis_skins"],
        min_length=1,
        description="Площадки для отслеживания",
    )


# 2. Запрос на изменение целевой цены
class ItemTrackUpdate(BaseModel):
    target_price: Decimal = Field(gt=0, decimal_places=2)


# 4. Ответ от площадки
class MarketPriceResponse(BaseModel):
    source: str
    item_name: str
    price: Decimal
    url: str
    currency: str = "USD"


# 3. Карточка отслеживаемого предмета, которую видит пользователь
class UserItemResponse(BaseModel):
    item_id: int
    item_name: str
    target_price: Decimal
    last_notified_price: Decimal | None = None
    created_at: datetime
    markets: list[str]
    latest_prices: list[MarketPriceResponse] = Field(default_factory=list)
    prices_checked_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


# 5. Запрос на изменение площадки
class ItemMarketsUpdate(BaseModel):
    markets: list[MarketSource] = Field(min_length=1, description="Выбери хотя бы одну площадку")
