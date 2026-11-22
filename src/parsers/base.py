import httpx
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal


@dataclass
class MarketPrice:
    source: str
    item_name: str
    price: Decimal
    url: str
    currency: str = "USD"


class PriceParser(ABC):
    HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }
    
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    @abstractmethod
    async def get_price(self, item_name: str) -> MarketPrice | None:
        """
        Возвращает цену с площадки или None при отсутствии предмета

        item_name: Название предмета
        """
        pass