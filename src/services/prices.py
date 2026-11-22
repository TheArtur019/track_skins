import asyncio
import httpx
from src.parsers.base import MarketPrice
from src.parsers import SteamParser, LisSkinsParser, CSFloatParser
import logging


logger = logging.getLogger(__name__)


async def get_prices(item_name: str, client: httpx.AsyncClient) -> list[MarketPrice]:
    steam = SteamParser(client)
    lis = LisSkinsParser(client)
    csfloat = CSFloatParser(client)
    raw_results = await asyncio.gather(
        steam.get_price(item_name),
        lis.get_price(item_name),
        csfloat.get_price(item_name),
    )
    results = [price for price in raw_results if price is not None]
    if not results:
        logger.warning("[%s] ни одна площадка не вернула цену", item_name)
        return []

    logger.info("Получена цена [%s] %s/3 площадок, лучшая цена: %s",
                item_name, len(results), min(p.price for p in results))
    return results
