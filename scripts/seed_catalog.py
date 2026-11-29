"""Засев популярных предметов из снимка каталога в таблицу catalog_items.

Скрипт идемпотентен: повторный запуск обновляет существующие записи,
а предметы, которых больше нет в снимке, снимает с топа
(popularity_rank = NULL), не удаляя их.

Флаг ``--prune`` дополнительно удаляет из таблицы все записи вне топа,
например старые дешёвые скины после ужесточения фильтра по цене.

Запуск:
    python -m scripts.seed_catalog
    python -m scripts.seed_catalog --input data/steam_popular_skins.json
    python -m scripts.seed_catalog --dry-run
    python -m scripts.seed_catalog --prune
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any, TypedDict, cast

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.connection import async_session_maker
from src.database.models import CatalogItem

logger = logging.getLogger("seed_catalog")

DEFAULT_INPUT = "data/steam_popular_skins.json"
DEFAULT_BATCH_SIZE = 100


class CatalogRow(TypedDict):
    market_hash_name: str
    search_name: str
    weapon: str
    skin_name: str | None
    exterior: str | None
    stattrak: bool
    souvenir: bool
    rarity: str | None
    image_url: str | None
    steam_url: str | None
    popularity_rank: int


def optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def optional_bool(value: object, field: str, item_name: str) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    raise RuntimeError(f"{item_name}: поле {field} должно быть true или false")


def load_snapshot(path: Path) -> list[dict[str, object]]:
    """Читает и проверяет JSON-снимок, созданный fetch_catalog_from_market."""
    if not path.is_file():
        raise RuntimeError(
            f"Не найден снимок {path}. "
            "Сначала запустите: python -m scripts.fetch_catalog_from_market"
        )

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{path}: некорректный JSON") from exc

    if not isinstance(data, dict):
        raise RuntimeError(f"{path}: ожидался объект с полем items")

    items = data.get("items")
    if not isinstance(items, list) or not items:
        raise RuntimeError(f"{path}: нет непустого массива items")

    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise RuntimeError(f"{path}: элемент #{index} не является объектом")

    declared = data.get("count")
    if declared is not None:
        try:
            declared_count = int(str(declared))
        except (TypeError, ValueError) as exc:
            raise RuntimeError(f"{path}: некорректный count={declared!r}") from exc
        if declared_count != len(items):
            raise RuntimeError(
                f"{path}: count={declared_count}, а items={len(items)}"
            )

    return cast(list[dict[str, object]], items)


def normalize_item(raw: dict[str, object], fallback_rank: int) -> CatalogRow:
    """Приводит запись снимка к набору колонок CatalogItem."""
    name = optional_str(raw.get("market_hash_name"))
    if not name:
        raise RuntimeError(f"Элемент #{fallback_rank}: пустой market_hash_name")

    search_name = optional_str(raw.get("search_name"))
    if not search_name:
        raise RuntimeError(f"{name}: пустое поле search_name")

    weapon = optional_str(raw.get("weapon"))
    if not weapon:
        raise RuntimeError(f"{name}: пустое поле weapon")

    rank_raw = raw.get("popularity_rank")
    try:
        rank = int(str(rank_raw)) if rank_raw is not None else fallback_rank
    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            f"{name}: некорректный popularity_rank={rank_raw!r}"
        ) from exc
    if rank < 1:
        raise RuntimeError(f"{name}: popularity_rank должен быть >= 1")

    return CatalogRow(
        market_hash_name=name,
        search_name=search_name,
        weapon=weapon,
        skin_name=optional_str(raw.get("skin_name")),
        exterior=optional_str(raw.get("exterior")),
        stattrak=optional_bool(raw.get("stattrak"), "stattrak", name),
        souvenir=optional_bool(raw.get("souvenir"), "souvenir", name),
        rarity=optional_str(raw.get("rarity")),
        image_url=optional_str(raw.get("image_url")),
        steam_url=optional_str(raw.get("steam_url")),
        popularity_rank=rank,
    )


def validate_rows(rows: list[CatalogRow]) -> None:
    names = [row["market_hash_name"] for row in rows]
    if len(set(names)) != len(names):
        raise RuntimeError("В снимке есть дубли market_hash_name")

    ranks = [row["popularity_rank"] for row in rows]
    if len(set(ranks)) != len(ranks):
        raise RuntimeError("В снимке есть дубли popularity_rank")


def chunked(rows: list[CatalogRow], size: int) -> Iterator[list[CatalogRow]]:
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


async def upsert_batch(session: AsyncSession, rows: list[CatalogRow]) -> None:
    """Вставляет пачку или обновляет существующие записи по market_hash_name."""
    insert_stmt = insert(CatalogItem).values(
        [dict(row) for row in rows]
    )
    statement = insert_stmt.on_conflict_do_update(
        index_elements=["market_hash_name"],
        set_={
            "search_name": insert_stmt.excluded.search_name,
            "weapon": insert_stmt.excluded.weapon,
            "skin_name": insert_stmt.excluded.skin_name,
            "exterior": insert_stmt.excluded.exterior,
            "stattrak": insert_stmt.excluded.stattrak,
            "souvenir": insert_stmt.excluded.souvenir,
            "rarity": insert_stmt.excluded.rarity,
            "image_url": insert_stmt.excluded.image_url,
            "steam_url": insert_stmt.excluded.steam_url,
            "popularity_rank": insert_stmt.excluded.popularity_rank,
            "updated_at": func.now(),
        },
    )
    await session.execute(statement)


async def demote_missing(session: AsyncSession, names: list[str]) -> int:
    """Снимает с топа записи, которых нет в новом снимке."""
    if not names:
        return 0

    result = await session.execute(
        update(CatalogItem)
        .where(CatalogItem.market_hash_name.notin_(names))
        .where(CatalogItem.popularity_rank.is_not(None))
        .values(popularity_rank=None, updated_at=func.now())
    )
    return cast(CursorResult[tuple[Any, ...]], result).rowcount or 0


async def prune_demoted(session: AsyncSession) -> int:
    """Удаляет записи вне топа (popularity_rank IS NULL)."""
    result = await session.execute(
        delete(CatalogItem).where(CatalogItem.popularity_rank.is_(None))
    )
    return cast(CursorResult[tuple[Any, ...]], result).rowcount or 0


async def run(args: argparse.Namespace) -> None:
    raw_items = load_snapshot(Path(args.input))
    rows = [
        normalize_item(raw, index)
        for index, raw in enumerate(raw_items, start=1)
    ]
    validate_rows(rows)

    logger.info("Снимок: %s, записей: %s", args.input, len(rows))

    if args.dry_run:
        logger.info("Dry-run: запись в БД пропущена")
        return

    names = [row["market_hash_name"] for row in rows]

    async with async_session_maker() as session:
        async with session.begin():
            for batch in chunked(rows, args.batch_size):
                await upsert_batch(session, batch)
            demoted = await demote_missing(session, names)

        total = await session.scalar(
            select(func.count()).select_from(CatalogItem)
        )
        popular = await session.scalar(
            select(func.count())
            .select_from(CatalogItem)
            .where(CatalogItem.popularity_rank.is_not(None))
        )

    logger.info("Загружено (upsert): %s", len(rows))
    logger.info("Снято с топа: %s", demoted)
    logger.info(
        "В catalog_items всего: %s, из них в топе: %s",
        total or 0,
        popular or 0,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Засевает catalog_items из снимка каталога.",
    )
    parser.add_argument(
        "--input",
        default=DEFAULT_INPUT,
        help=f"Путь к JSON-снимку (по умолчанию {DEFAULT_INPUT}).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"Размер пачки upsert (по умолчанию {DEFAULT_BATCH_SIZE}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Проверить снимок, но не писать в БД.",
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

    if args.batch_size < 1:
        logger.error("--batch-size должен быть >= 1")
        raise SystemExit(2)

    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        logger.warning("Остановлено пользователем")
        raise SystemExit(130)
    except Exception:
        logger.exception("Не удалось засеять каталог")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
