from decimal import Decimal
from urllib.parse import quote

from src.parsers.base import MarketPrice, PriceParser
import logging


logger = logging.getLogger(__name__)


class SteamParser(PriceParser):
    URL = "https://steamcommunity.com/market/priceoverview/"

    async def get_price(self, item_name: str) -> MarketPrice | None:
        params = {
            "appid": 730,
            "currency": 1,
            "market_hash_name": item_name,
        }
        item_url = f"https://steamcommunity.com/market/listings/730/{quote(item_name)}"
        try:
            response = await self.client.get(
                self.URL,
                params=params,
                headers=self.HEADERS,
            )

            if response.status_code != 200:
                logger.error("[Steam] %s: HTTP %s", item_name, response.status_code)
                return None

            data = response.json()
            if not data.get("success") or not data.get("lowest_price"):
                logger.info("[Steam] %s: цены нет", item_name)
                return None

            raw_price = (
                data["lowest_price"][1:]
                .replace(",", ".")
                .replace(" ", "")
                .replace("\xa0", "")
            )

            return MarketPrice(
                source="steam",
                item_name=item_name,
                price=Decimal(raw_price),
                url=item_url,
            )

        except Exception:
            logger.exception("[Steam] %s: исключение", item_name)
            return None