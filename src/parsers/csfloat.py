from decimal import Decimal
from urllib.parse import quote

from src.parsers.base import MarketPrice, PriceParser
import logging


logger = logging.getLogger(__name__)


class CSFloatParser(PriceParser):
    URL = "https://api.openskin.dev/v1/prices/csfloat"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }

    async def get_price(self, item_name: str) -> MarketPrice | None:
        params = {
            "item": item_name,
        }
        item_url = f"https://csfloat.com/search?market_hash_name={quote(item_name)}"

        try:
            response = await self.client.get(
                self.URL,
                params=params,
                headers=self.HEADERS,
                timeout=10.0,
            )

            if response.status_code != 200:
                logger.error("[Csfloat] %s: HTTP %s", item_name, response.status_code)
                return None

            data = response.json()

            raw_price = data.get("highest_bid")

            if raw_price is not None:
                return MarketPrice(
                    source="csfloat",
                    item_name=item_name,
                    price=Decimal(str(raw_price)),
                    url=item_url,
                    currency=data.get("currency", "USD"),
                )

            logger.info("[Csfloat] %s: цены нет", item_name)
            return None

        except Exception:
            logger.exception("[Csfloat] %s: исключение", item_name)
            return None