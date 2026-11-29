"""Сбор популярных предметов CS2 из Steam Market Search.

ВНИМАНИЕ: Steam Market Search блокирует автоматические запросы.
Рабочая альтернатива — ``scripts.fetch_catalog_from_market``
(ByMykel + Waxpeer), она пишет снимок в том же формате.

Скрипт делает несколько запросов к Steam, фильтрует предметы по типу,
нормализует названия и сохраняет снимок в JSON. В рантайме приложения
Steam не вызывается — используются только данные из БД.

Запуск:
    python -m scripts.fetch_popular_skins
    python -m scripts.fetch_popular_skins --limit 300 --delay 1.5
    python -m scripts.fetch_popular_skins --output data/steam_popular_skins.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import httpx

logger = logging.getLogger("fetch_popular_skins")

STEAM_ACTIONS_URL = "https://steamcommunity.com/market/actions"
STEAM_IMAGE_URL = "https://community.cloudflare.steamstatic.com/economy/image"
STEAM_LISTING_URL = "https://steamcommunity.com/market/listings"

APP_ID = 730
DEFAULT_LIMIT = 300
DEFAULT_OUTPUT = "data/steam_popular_skins.json"
DEFAULT_DELAY = 1.5
DEFAULT_MAX_PAGES = 20
MARKET_TYPE_FILTERS = (
    "CSGO_Type_SMG",
    "CSGO_Type_SniperRifle",
    "CSGO_Type_Machinegun",
    "CSGO_Type_Knife",
    "CSGO_Type_Shotgun",
    "CSGO_Type_Rifle",
    "CSGO_Type_Pistol",
)

# Только оружие, ножи и перчатки — без кейсов, стикеров, агентов и музыки.
SKIN_TYPES = {
    "Pistol",
    "Rifle",
    "SMG",
    "Shotgun",
    "Machinegun",
    "Sniper Rifle",
    "Knife",
    "Gloves",
}

EXTERIORS = (
    "Factory New",
    "Minimal Wear",
    "Field-Tested",
    "Well-Worn",
    "Battle-Scarred",
)

EXTERIOR_SHORT = {
    "Factory New": "fn",
    "Minimal Wear": "mw",
    "Field-Tested": "ft",
    "Well-Worn": "ww",
    "Battle-Scarred": "bs",
}

# Цвета имён Steam -> редкость CS2.
RARITY_BY_COLOR = {
    "#b0c3d9": "Consumer Grade",
    "#5e98d9": "Industrial Grade",
    "#4b69ff": "Mil-Spec Grade",
    "#8847ff": "Restricted",
    "#d32ce6": "Classified",
    "#eb4b4b": "Covert",
    "#e4ae39": "Contraband",
    "#ffd700": "Exceedingly Rare",
}

STATTRAK_PREFIX = "StatTrak™ "
SOUVENIR_PREFIX = "Souvenir "

EXTERIOR_RE = re.compile(r"^(?P<base>.+?)\s*\((?P<exterior>[^()]+)\)\s*$")

RETRY_STATUSES = {429, 500, 502, 503, 504}
RATE_LIMIT_RETRY_DELAY = 30.0
MAX_RETRY_AFTER = 300.0

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}


def split_exterior(name: str) -> tuple[str, str | None]:
    """Отделяет состояние предмета от базового названия."""
    match = EXTERIOR_RE.match(name)
    if match is None:
        return name.strip(), None

    exterior = match.group("exterior").strip()
    if exterior not in EXTERIORS:
        return name.strip(), None

    return match.group("base").strip(), exterior


def parse_item_name(name: str) -> dict[str, object]:
    """Разбирает market_hash_name на оружие, скин, состояние и флаги."""
    stattrak = name.startswith(STATTRAK_PREFIX)
    if stattrak:
        name = name[len(STATTRAK_PREFIX):]

    souvenir = name.startswith(SOUVENIR_PREFIX)
    if souvenir:
        name = name[len(SOUVENIR_PREFIX):]

    base_name, exterior = split_exterior(name)

    if " | " in base_name:
        weapon, skin_name = base_name.split(" | ", 1)
    else:
        weapon, skin_name = base_name, None

    return {
        "base_name": base_name,
        "weapon": weapon.strip() or None,
        "skin_name": skin_name.strip() if skin_name else None,
        "exterior": exterior,
        "stattrak": stattrak,
        "souvenir": souvenir,
    }


def build_search_name(
    base_name: str,
    *,
    stattrak: bool,
    souvenir: bool,
    exterior: str | None,
) -> str:
    """Собирает нормализованную строку для поиска."""
    tokens = [base_name]
    if stattrak:
        tokens.insert(0, "stattrak")
    if souvenir:
        tokens.insert(0, "souvenir")
    if exterior:
        tokens.append(f"({exterior.lower()})")
        tokens.append(EXTERIOR_SHORT[exterior])

    value = " ".join(tokens).lower().replace("™", "").replace("★", "")
    return " ".join(value.split())


def build_image_url(icon_url: str | None) -> str | None:
    if not icon_url:
        return None
    return f"{STEAM_IMAGE_URL}/{icon_url}/256fx256f"


def build_steam_url(market_hash_name: str) -> str:
    return f"{STEAM_LISTING_URL}/{APP_ID}/{quote(market_hash_name, safe='')}"


def build_record(result: dict) -> dict[str, object] | None:
    """Превращает результат Steam в запись каталога или отбрасывает её."""
    asset = result.get("asset_description") or {}
    item_type = str(asset.get("type") or "").strip()
    if not any(
        item_type == skin_type or item_type.endswith(f" {skin_type}")
        for skin_type in SKIN_TYPES
    ):
        return None

    market_hash_name = str(
        result.get("hash_name") or asset.get("market_hash_name") or ""
    ).strip()
    if not market_hash_name:
        return None

    parsed = parse_item_name(market_hash_name)
    if not parsed["weapon"]:
        return None

    exterior = parsed["exterior"]
    color = str(asset.get("name_color") or "").strip().lower()

    return {
        "market_hash_name": market_hash_name,
        "search_name": build_search_name(
            str(parsed["base_name"]),
            stattrak=bool(parsed["stattrak"]),
            souvenir=bool(parsed["souvenir"]),
            exterior=exterior if isinstance(exterior, str) else None,
        ),
        "weapon": parsed["weapon"],
        "skin_name": parsed["skin_name"],
        "exterior": exterior,
        "stattrak": parsed["stattrak"],
        "souvenir": parsed["souvenir"],
        "rarity": RARITY_BY_COLOR.get(color),
        "image_url": build_image_url(asset.get("icon_url")),
        "steam_url": build_steam_url(market_hash_name),
        "sell_listings": result.get("sell_listings", result.get("cSellOrders")),
    }


def retry_delay(attempt: int, response: httpx.Response | None = None) -> float:
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return min(max(float(retry_after), 0.0), MAX_RETRY_AFTER)
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(retry_after)
                except (TypeError, ValueError, OverflowError):
                    retry_at = None
                if retry_at is not None:
                    if retry_at.tzinfo is None:
                        retry_at = retry_at.replace(tzinfo=timezone.utc)
                    wait = (retry_at - datetime.now(timezone.utc)).total_seconds()
                    return min(max(wait, 0.0), MAX_RETRY_AFTER)
        if response.status_code == 429:
            return RATE_LIMIT_RETRY_DELAY
    return float(2 ** attempt)


async def fetch_page(
    client: httpx.AsyncClient,
    start: int,
    *,
    attempts: int = 3,
) -> dict:
    """Загружает страницу результатов нового Steam Market."""
    query = [
        {
            "appid": APP_ID,
            "filters": {"Type": list(MARKET_TYPE_FILTERS)},
            "price": {"eCurrency": 3},
            "accessoryFilters": {},
            "start": start,
        }
    ]
    params = {
        "q": "Search",
        "qp": json.dumps(query, separators=(",", ":")),
    }

    for attempt in range(1, attempts + 1):
        try:
            response = await client.get(STEAM_ACTIONS_URL, params=params)
            response.raise_for_status()

            try:
                data = response.json()
            except ValueError as exc:
                raise RuntimeError(
                    f"Steam вернул не JSON (start={start}, "
                    f"status={response.status_code})"
                ) from exc

            page_data = data.get("data") if isinstance(data, dict) else None
            if not isinstance(page_data, dict):
                raise RuntimeError(
                    f"Steam вернул неожиданный формат поиска (start={start})"
                )
            results = page_data.get("results")
            if not isinstance(results, list):
                raise RuntimeError(
                    f"В ответе Steam нет массива results (start={start})"
                )

            return {
                "total_count": page_data.get("total_count", 0),
                "results": results,
            }

        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status not in RETRY_STATUSES or attempt == attempts:
                raise
            if status == 429 and not exc.response.headers.get("Retry-After", "").strip():
                raise RuntimeError(
                    "Steam ограничил частоту запросов (429) и не указал "
                    "Retry-After; повтор прекращён, чтобы не усиливать блокировку."
                ) from exc
            wait = retry_delay(attempt, exc.response)

        except httpx.RequestError:
            if attempt == attempts:
                raise
            wait = retry_delay(attempt)

        logger.warning(
            "Повтор start=%s через %.1f с (попытка %s/%s)",
            start,
            wait,
            attempt,
            attempts,
        )
        await asyncio.sleep(wait)

    raise RuntimeError(f"Не удалось получить страницу Steam (start={start})")


async def fetch_popular(
    *,
    limit: int,
    delay: float,
    max_pages: int,
) -> list[dict[str, object]]:
    """Собирает до ``limit`` популярных предметов, сохраняя порядок Steam."""
    items: list[dict[str, object]] = []
    seen: set[str] = set()
    start = 0
    total_count: int | None = None

    async with httpx.AsyncClient(
        headers=HEADERS,
        timeout=httpx.Timeout(30.0),
        follow_redirects=True,
    ) as client:
        for page in range(1, max_pages + 1):
            data = await fetch_page(client, start)

            if total_count is None:
                total_count = int(data.get("total_count") or 0)
                logger.info("Steam: всего предметов на маркете — %s", total_count)

            results = data.get("results") or []
            if not results:
                logger.warning("Пустая страница start=%s, останавливаемся", start)
                break

            for result in results:
                record = build_record(result)
                if record is None:
                    continue

                name = str(record["market_hash_name"])
                if name in seen:
                    continue

                seen.add(name)
                items.append(record)

                if len(items) >= limit:
                    break

            logger.info(
                "Страница %s (start=%s): собрано %s/%s",
                page,
                start,
                len(items),
                limit,
            )

            if len(items) >= limit:
                break

            start += len(results)
            if total_count and start >= total_count:
                logger.info("Достигнут конец списка Steam")
                break

            if delay > 0:
                await asyncio.sleep(delay)

    for rank, item in enumerate(items, start=1):
        item["popularity_rank"] = rank

    return items


def validate_items(items: list[dict[str, object]], limit: int) -> None:
    """Проверяет снимок перед записью, чтобы не сохранить мусор."""
    if len(items) != limit:
        raise RuntimeError(
            f"Ожидалось {limit} предметов, получено {len(items)}. "
            "Увеличьте --max-pages или проверьте фильтры/ответ Steam."
        )

    names = [str(item["market_hash_name"]) for item in items]
    if len(set(names)) != len(names):
        raise RuntimeError("В снимке есть дубли market_hash_name")

    for item in items:
        name = str(item["market_hash_name"])
        exterior = item.get("exterior")
        if exterior is not None and exterior not in EXTERIORS:
            raise RuntimeError(f"Неизвестное состояние у {name!r}: {exterior!r}")
        if not item.get("weapon"):
            raise RuntimeError(f"Не удалось определить оружие у {name!r}")
        if not item.get("search_name"):
            raise RuntimeError(f"Пустой search_name у {name!r}")


def write_snapshot(path: Path, items: list[dict[str, object]], limit: int) -> None:
    payload = {
        "fetched_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "source": "steam_market_search_popular",
        "limit": limit,
        "count": len(items),
        "items": items,
    }

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info("Снимок сохранён: %s (%s записей)", path, len(items))


async def run(args: argparse.Namespace) -> None:
    items = await fetch_popular(
        limit=args.limit,
        delay=args.delay,
        max_pages=args.max_pages,
    )
    validate_items(items, args.limit)
    write_snapshot(Path(args.output), items, args.limit)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Собирает популярные предметы CS2 из Steam Market Search.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Сколько предметов собрать (по умолчанию {DEFAULT_LIMIT}).",
    )
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help=f"Путь к JSON-снимку (по умолчанию {DEFAULT_OUTPUT}).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY,
        help=f"Пауза между страницами в секундах (по умолчанию {DEFAULT_DELAY}).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=DEFAULT_MAX_PAGES,
        help=f"Максимум страниц Steam (по умолчанию {DEFAULT_MAX_PAGES}).",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Уровень логирования.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        logger.warning("Остановлено пользователем")
        raise SystemExit(130)
    except Exception:
        logger.exception("Не удалось собрать популярные предметы")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
