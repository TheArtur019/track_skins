"""Сбор популярных предметов CS2 из ByMykel + Waxpeer.

Steam Market Search блокирует автоматические запросы, поэтому скрипт
использует два публичных источника без API-ключа:

* ByMykel CSGO-API — метаданные предметов (редкость, картинка, категория);
* Waxpeer — публичный прайс-лист, где ``count`` = число активных лотов.

Популярность считается по числу лотов (ликвидность), а цена берётся из
Waxpeer (``min``, в центах). По умолчанию отбрасываются предметы дешевле $1.
В топ попадают 30 ножей и 30 перчаток, остальные места занимают скины;
квоты меняются флагами ``--knife-quota``/``--glove-quota``. Скрипт формирует
снимок в формате, который читает ``scripts.seed_catalog``.

Запуск:
    python -m scripts.fetch_catalog_from_market
    python -m scripts.fetch_catalog_from_market --min-price 1
    python -m scripts.fetch_catalog_from_market --limit 300
    python -m scripts.fetch_catalog_from_market --min-count 5
    python -m scripts.fetch_catalog_from_market --knife-quota 0 --glove-quota 0
    python -m scripts.fetch_catalog_from_market \
        --bymykel-file data/bymykel_skins.json \
        --waxpeer-file data/waxpeer_prices.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import TypedDict

import httpx

from scripts.fetch_popular_skins import (
    EXTERIORS,
    build_search_name,
    build_steam_url,
    parse_item_name,
    retry_delay,
)

logger = logging.getLogger("fetch_catalog_from_market")

BYMYKEL_URL = (
    "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/"
    "public/api/en/skins_not_grouped.json"
)
WAXPEER_URL = "https://api.waxpeer.com/v1/prices?game=csgo"

DEFAULT_LIMIT = 300
DEFAULT_OUTPUT = "data/steam_popular_skins.json"
DEFAULT_MIN_COUNT = 1
DEFAULT_MIN_PRICE_USD = 1.0
DEFAULT_KNIFE_QUOTA = 30
DEFAULT_GLOVE_QUOTA = 30

RETRY_STATUSES = {429, 500, 502, 503, 504}

# Категории ByMykel, которые считаем скинами/ножами/перчатками.
SKIN_CATEGORIES = {
    "pistols",
    "rifles",
    "smgs",
    "shotguns",
    "machineguns",
    "sniper rifles",
    "knives",
    "gloves",
}

# Типы Waxpeer, которые считаем скинами/ножами/перчатками.
WAXPEER_SKIN_TYPES = {
    "pistol",
    "pistols",
    "rifle",
    "rifles",
    "smg",
    "smgs",
    "shotgun",
    "shotguns",
    "machinegun",
    "machineguns",
    "machine gun",
    "machine guns",
    "sniper rifle",
    "sniper rifles",
    "sniperrifle",
    "sniperrifles",
    "knife",
    "knives",
    "glove",
    "gloves",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
}


class WaxpeerEntry(TypedDict):
    count: int
    type: str
    rarity: str
    img: str
    min_price: int
    steam_price: int


class MetadataEntry(TypedDict):
    category: str | None
    rarity: str | None
    image: str | None


class CatalogRecord(TypedDict):
    market_hash_name: str
    search_name: str
    weapon: str
    skin_name: str | None
    exterior: str | None
    stattrak: bool
    souvenir: bool
    rarity: str | None
    image_url: str | None
    steam_url: str
    popularity_rank: int


def normalize_key(name: str) -> str:
    """Ключ для нестрогого сопоставления названий ByMykel и Waxpeer."""
    cleaned = name.replace("™", "").replace("★", "")
    return " ".join(cleaned.split()).lower()


def nested_name(value: object) -> str | None:
    """Достаёт ``name`` из вложенного объекта ByMykel."""
    if isinstance(value, dict):
        name = value.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return None


def to_int(value: object) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value.strip()))
        except ValueError:
            return 0
    return 0


def min_positive(first: int, second: int) -> int:
    """Возвращает минимальное положительное значение из двух (0 — нет данных)."""
    values = [value for value in (first, second) if value > 0]
    return min(values) if values else 0


def entry_price_cents(entry: WaxpeerEntry) -> int:
    """Цена предмета в центах: минимум Waxpeer, иначе цена Steam."""
    return entry["min_price"] or entry["steam_price"]


def passes_price(entry: WaxpeerEntry, min_price_usd: float) -> bool:
    """Проверяет, что предмет не дешевле указанной цены в USD."""
    return entry_price_cents(entry) >= round(min_price_usd * 100)


def read_json(path: Path) -> object:
    """Читает локальный JSON-файл вместо сетевого запроса."""
    if not path.is_file():
        raise RuntimeError(f"Не найден файл {path}")

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path}: некорректный JSON") from exc


async def fetch_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    attempts: int,
) -> object:
    """Загружает JSON с повторами для 429/5xx и сетевых ошибок."""
    for attempt in range(1, attempts + 1):
        try:
            response = await client.get(url)
        except httpx.RequestError as exc:
            if attempt == attempts:
                raise
            wait = float(2 ** attempt)
            logger.warning(
                "Сетевая ошибка %s, повтор через %.1f с (%s/%s)",
                exc,
                wait,
                attempt,
                attempts,
            )
            await asyncio.sleep(wait)
            continue

        if response.status_code in RETRY_STATUSES and attempt < attempts:
            wait = retry_delay(attempt, response)
            logger.warning(
                "HTTP %s от %s, повтор через %.1f с (%s/%s)",
                response.status_code,
                url,
                wait,
                attempt,
                attempts,
            )
            await asyncio.sleep(wait)
            continue

        response.raise_for_status()

        try:
            return response.json()
        except ValueError as exc:
            preview = response.text[:200].replace("\n", " ")
            raise RuntimeError(f"{url}: ответ не JSON: {preview!r}") from exc

    raise RuntimeError(f"Не удалось загрузить {url}")


def build_metadata_map(
    bymykel: object,
) -> tuple[dict[str, MetadataEntry], dict[str, MetadataEntry]]:
    """Строит карты ``market_hash_name -> метаданные`` (точную и нормализованную)."""
    if not isinstance(bymykel, list):
        raise RuntimeError("ByMykel: ожидался массив предметов")

    exact: dict[str, MetadataEntry] = {}
    normalized: dict[str, MetadataEntry] = {}

    for raw in bymykel:
        if not isinstance(raw, dict):
            continue

        name = raw.get("market_hash_name")
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()

        category = nested_name(raw.get("category"))
        if category is None or category.lower() not in SKIN_CATEGORIES:
            continue

        image = raw.get("image")
        entry = MetadataEntry(
            category=category,
            rarity=nested_name(raw.get("rarity")),
            image=image.strip() if isinstance(image, str) and image.strip() else None,
        )

        exact.setdefault(name, entry)
        normalized.setdefault(normalize_key(name), entry)

    return exact, normalized


def aggregate_waxpeer(payload: object) -> dict[str, WaxpeerEntry]:
    """Собирает прайс-лист Waxpeer, суммируя ``count`` у одинаковых имён."""
    if not isinstance(payload, dict):
        raise RuntimeError("Waxpeer: ожидался объект с полем items")

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise RuntimeError("Waxpeer: нет непустого массива items")

    result: dict[str, WaxpeerEntry] = {}

    for raw in items:
        if not isinstance(raw, dict):
            continue

        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        name = name.strip()

        count = to_int(raw.get("count"))
        min_price = to_int(raw.get("min"))
        steam_price = to_int(raw.get("steam_price"))
        entry = result.get(name)
        if entry is None:
            result[name] = WaxpeerEntry(
                count=count,
                type=str(raw.get("type") or "").strip(),
                rarity=str(raw.get("rarity") or "").strip(),
                img=str(raw.get("img") or "").strip(),
                min_price=min_price,
                steam_price=steam_price,
            )
        else:
            entry["count"] += count
            entry["min_price"] = min_positive(entry["min_price"], min_price)
            entry["steam_price"] = min_positive(
                entry["steam_price"], steam_price
            )

    return result


def is_skin(entry: WaxpeerEntry, metadata: MetadataEntry | None) -> bool:
    """Проверяет, что предмет — скин/нож/перчатки, а не кейс или стикер."""
    if entry["type"].lower() in WAXPEER_SKIN_TYPES:
        return True

    if metadata is not None:
        category = metadata["category"]
        if category is not None and category.lower() in SKIN_CATEGORIES:
            return True

    return False


def item_group(entry: WaxpeerEntry, metadata: MetadataEntry | None) -> str:
    """Относит предмет к группе ``knife``, ``gloves`` или ``skin``."""
    if metadata is not None:
        category = (metadata["category"] or "").lower()
        if category == "knives":
            return "knife"
        if category == "gloves":
            return "gloves"

    item_type = entry["type"].lower()
    if item_type in {"knife", "knives"}:
        return "knife"
    if item_type in {"glove", "gloves"}:
        return "gloves"

    return "skin"


def build_record(
    name: str,
    entry: WaxpeerEntry,
    metadata: MetadataEntry | None,
) -> CatalogRecord | None:
    """Превращает предмет Waxpeer в запись каталога."""
    parsed = parse_item_name(name)

    weapon = parsed.get("weapon")
    if not isinstance(weapon, str) or not weapon.strip():
        return None

    base_name = parsed.get("base_name")
    if not isinstance(base_name, str) or not base_name.strip():
        return None

    exterior_raw = parsed.get("exterior")
    exterior = exterior_raw if isinstance(exterior_raw, str) else None
    if exterior is not None and exterior not in EXTERIORS:
        return None

    skin_raw = parsed.get("skin_name")
    skin_name = (
        skin_raw.strip()
        if isinstance(skin_raw, str) and skin_raw.strip()
        else None
    )

    stattrak = bool(parsed.get("stattrak"))
    souvenir = bool(parsed.get("souvenir"))

    search_name = build_search_name(
        base_name.strip(),
        stattrak=stattrak,
        souvenir=souvenir,
        exterior=exterior,
    )

    rarity = metadata["rarity"] if metadata is not None else None
    if not rarity:
        rarity = entry["rarity"] or None

    image_url = metadata["image"] if metadata is not None else None
    if not image_url:
        image_url = entry["img"] or None

    return CatalogRecord(
        market_hash_name=name,
        search_name=search_name,
        weapon=weapon.strip(),
        skin_name=skin_name,
        exterior=exterior,
        stattrak=stattrak,
        souvenir=souvenir,
        rarity=rarity,
        image_url=image_url,
        steam_url=build_steam_url(name),
        popularity_rank=0,
    )


def validate_items(
    items: list[CatalogRecord],
    limit: int,
    *,
    allow_fewer: bool,
) -> None:
    if not items:
        raise RuntimeError("Не удалось собрать ни одного предмета")

    if not allow_fewer and len(items) != limit:
        raise RuntimeError(
            f"Ожидалось {limit} предметов, получено {len(items)}. "
            "Проверьте доступность Waxpeer/ByMykel или запустите "
            "с флагом --allow-fewer."
        )

    names = [item["market_hash_name"] for item in items]
    if len(set(names)) != len(names):
        raise RuntimeError("В снимке есть дубли market_hash_name")

    ranks = [item["popularity_rank"] for item in items]
    if len(set(ranks)) != len(ranks):
        raise RuntimeError("В снимке есть дубли popularity_rank")

    for item in items:
        name = item["market_hash_name"]
        exterior = item["exterior"]
        if exterior is not None and exterior not in EXTERIORS:
            raise RuntimeError(f"Неизвестное состояние у {name!r}: {exterior!r}")
        if not item["weapon"]:
            raise RuntimeError(f"Не удалось определить оружие у {name!r}")
        if not item["search_name"]:
            raise RuntimeError(f"Пустой search_name у {name!r}")


def write_snapshot(
    path: Path,
    items: list[CatalogRecord],
    limit: int,
) -> None:
    payload = {
        "fetched_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "source": "bymykel+waxpeer",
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
    async with httpx.AsyncClient(
        headers=HEADERS,
        timeout=httpx.Timeout(120.0),
        follow_redirects=True,
    ) as client:
        if args.bymykel_file:
            logger.info("ByMykel: читаю %s", args.bymykel_file)
            bymykel = read_json(Path(args.bymykel_file))
        else:
            logger.info("ByMykel: загружаю %s", BYMYKEL_URL)
            bymykel = await fetch_json(client, BYMYKEL_URL, attempts=3)

        if args.waxpeer_file:
            logger.info("Waxpeer: читаю %s", args.waxpeer_file)
            waxpeer = read_json(Path(args.waxpeer_file))
        else:
            logger.info("Waxpeer: загружаю %s", WAXPEER_URL)
            waxpeer = await fetch_json(client, WAXPEER_URL, attempts=4)

    exact, normalized = build_metadata_map(bymykel)
    entries = aggregate_waxpeer(waxpeer)

    logger.info(
        "Waxpeer: предметов — %s, ByMykel: метаданных — %s",
        len(entries),
        len(exact),
    )
    logger.info(
        "Фильтры: min-count=%s, min-price=$%.2f",
        args.min_count,
        args.min_price,
    )

    candidates: list[tuple[int, str, CatalogRecord]] = []

    for name, entry in entries.items():
        count = entry["count"]
        if count < args.min_count:
            continue

        if not passes_price(entry, args.min_price):
            continue

        metadata = exact.get(name)
        if metadata is None:
            metadata = normalized.get(normalize_key(name))

        if not is_skin(entry, metadata):
            continue

        record = build_record(name, entry, metadata)
        if record is None:
            continue

        candidates.append((count, item_group(entry, metadata), record))

    logger.info("Кандидатов после фильтра: %s", len(candidates))

    candidates.sort(key=lambda item: (-item[0], item[2]["market_hash_name"]))

    knives = [
        (count, record)
        for count, group, record in candidates
        if group == "knife"
    ]
    gloves = [
        (count, record)
        for count, group, record in candidates
        if group == "gloves"
    ]
    skins = [
        (count, record)
        for count, group, record in candidates
        if group == "skin"
    ]
    everything = [(count, record) for count, _, record in candidates]

    logger.info(
        "Группы: ножи — %s, перчатки — %s, скины — %s",
        len(knives),
        len(gloves),
        len(skins),
    )

    selected: list[tuple[int, CatalogRecord]] = []
    used: set[str] = set()

    def take(group: list[tuple[int, CatalogRecord]], quota: int) -> None:
        for count, record in group:
            if quota <= 0:
                break
            name = record["market_hash_name"]
            if name in used:
                continue
            selected.append((count, record))
            used.add(name)
            quota -= 1

    take(knives, args.knife_quota)
    take(gloves, args.glove_quota)
    take(skins, args.limit - len(selected))
    take(everything, args.limit - len(selected))

    selected.sort(key=lambda item: (-item[0], item[1]["market_hash_name"]))
    records = [record for _, record in selected]

    for rank, record in enumerate(records, start=1):
        record["popularity_rank"] = rank

    prices = [
        entry_price_cents(entries[record["market_hash_name"]])
        for _, record in selected
    ]
    prices = [price for price in prices if price > 0]
    if prices:
        logger.info(
            "Цена выбранных: от $%.2f до $%.2f",
            min(prices) / 100,
            max(prices) / 100,
        )

    for count, record in selected[:10]:
        logger.debug(
            "#%s %s — %s лотов",
            record["popularity_rank"],
            record["market_hash_name"],
            count,
        )

    validate_items(records, args.limit, allow_fewer=args.allow_fewer)
    write_snapshot(Path(args.output), records, args.limit)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Собирает популярные предметы CS2 из ByMykel (метаданные) "
            "и Waxpeer (популярность)."
        ),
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
        "--min-count",
        type=int,
        default=DEFAULT_MIN_COUNT,
        help=(
            "Минимальное число лотов Waxpeer, чтобы предмет попал в выборку "
            f"(по умолчанию {DEFAULT_MIN_COUNT})."
        ),
    )
    parser.add_argument(
        "--min-price",
        type=float,
        default=DEFAULT_MIN_PRICE_USD,
        help=(
            "Минимальная цена предмета в USD "
            f"(по умолчанию {DEFAULT_MIN_PRICE_USD:.2f})."
        ),
    )
    parser.add_argument(
        "--knife-quota",
        type=int,
        default=DEFAULT_KNIFE_QUOTA,
        help=(
            "Сколько ножей оставить в топе "
            f"(по умолчанию {DEFAULT_KNIFE_QUOTA})."
        ),
    )
    parser.add_argument(
        "--glove-quota",
        type=int,
        default=DEFAULT_GLOVE_QUOTA,
        help=(
            "Сколько перчаток оставить в топе "
            f"(по умолчанию {DEFAULT_GLOVE_QUOTA})."
        ),
    )
    parser.add_argument(
        "--allow-fewer",
        action="store_true",
        help="Разрешить снимок меньше --limit (если данных не хватило).",
    )
    parser.add_argument(
        "--bymykel-file",
        default=None,
        help="Локальный JSON ByMykel вместо загрузки из сети.",
    )
    parser.add_argument(
        "--waxpeer-file",
        default=None,
        help="Локальный JSON Waxpeer вместо загрузки из сети.",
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

    if args.limit < 1:
        logger.error("--limit должен быть >= 1")
        raise SystemExit(2)

    if args.min_count < 0:
        logger.error("--min-count должен быть >= 0")
        raise SystemExit(2)

    if args.min_price < 0:
        logger.error("--min-price должен быть >= 0")
        raise SystemExit(2)

    if args.knife_quota < 0 or args.glove_quota < 0:
        logger.error("--knife-quota и --glove-quota должны быть >= 0")
        raise SystemExit(2)

    if args.knife_quota + args.glove_quota > args.limit:
        logger.error(
            "Сумма --knife-quota и --glove-quota (%s) больше --limit (%s)",
            args.knife_quota + args.glove_quota,
            args.limit,
        )
        raise SystemExit(2)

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
