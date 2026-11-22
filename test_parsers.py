import asyncio
import httpx
from src.logger import setup_logging
from src.services.prices import get_prices


async def main():
    item = "AK-47 | Redline (Field-Tested)"

    async with httpx.AsyncClient() as client:
        prices = await get_prices(item, client)
        for price in prices:
            print(price.source, price.price, price.currency, price.url)


if __name__ == "__main__":
    setup_logging()
    asyncio.run(main())