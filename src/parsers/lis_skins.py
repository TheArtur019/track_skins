from decimal import Decimal
from urllib.parse import quote

from src.parsers.base import MarketPrice, PriceParser
import logging


logger = logging.getLogger(__name__)


class LisSkinsParser(PriceParser):
    URL = "https://app.lis-skins.com/api/v2/skins"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://lis-skins.com/",
        "Origin": "https://lis-skins.com",
        "Sec-Ch-Ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-site",
    }

    async def get_price(self, item_name: str) -> MarketPrice | None:
        params = {
            "game_identifier": "csgo",
            "query": item_name,
        }

        try:
            response = await self.client.get(
                self.URL,
                params=params,
                headers=self.HEADERS,
                timeout=10.0,
            )

            if response.status_code != 200:
                logger.error("[Lis-skins] %s: HTTP %s", item_name, response.status_code)
                return None

            payload = response.json()
            items = payload.get("data", [])

            for entry in items:
                if entry.get("name") == item_name:
                    raw_price = entry.get("prepared_sale_price")
                    if raw_price is not None:
                        slug = entry.get("url")
                        item_url = (
                            f"https://lis-skins.com/market/csgo/{slug}"
                            if slug
                            else f"https://lis-skins.com/market/csgo/?query={quote(item_name)}"
                        )
                        return MarketPrice(
                            source="lis_skins",
                            item_name=item_name,
                            price=Decimal(str(raw_price)),
                            url=item_url,
                        )
            logger.info("[Lis-skins] %s: цены нет", item_name)
            return None

        except Exception:
            logger.exception("[Lis-skins] %s: исключение", item_name)
            return None