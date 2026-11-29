from scripts.fetch_catalog_from_market import (
    WaxpeerEntry,
    aggregate_waxpeer,
    build_metadata_map,
    build_record,
    is_skin,
    item_group,
    normalize_key,
    passes_price,
)


def waxpeer_entry(
    *,
    count: int = 1,
    type_: str = "Rifle",
    rarity: str = "",
    img: str = "",
    min_price: int = 1000,
    steam_price: int = 0,
) -> WaxpeerEntry:
    return WaxpeerEntry(
        count=count,
        type=type_,
        rarity=rarity,
        img=img,
        min_price=min_price,
        steam_price=steam_price,
    )


def test_normalize_key_strips_trademark_and_star() -> None:
    assert normalize_key("StatTrak™ ★ Karambit | Doppler") == (
        "stattrak karambit | doppler"
    )


def test_aggregate_waxpeer_sums_duplicate_counts() -> None:
    payload = {
        "items": [
            {
                "name": "AK-47 | Redline (Field-Tested)",
                "count": 10,
                "type": "Rifle",
                "rarity": "Classified",
                "img": "a",
                "min": 150,
                "steam_price": 200,
            },
            {
                "name": "AK-47 | Redline (Field-Tested)",
                "count": 5,
                "type": "Rifle",
                "rarity": "Classified",
                "img": "a",
                "min": 120,
                "steam_price": 180,
            },
        ]
    }

    result = aggregate_waxpeer(payload)

    entry = result["AK-47 | Redline (Field-Tested)"]
    assert entry["count"] == 15
    assert entry["type"] == "Rifle"
    assert entry["min_price"] == 120
    assert entry["steam_price"] == 180


def test_passes_price_uses_min_then_steam_price() -> None:
    assert passes_price(waxpeer_entry(min_price=100), 1.0) is True
    assert passes_price(waxpeer_entry(min_price=99), 1.0) is False
    assert passes_price(
        waxpeer_entry(min_price=0, steam_price=150), 1.0
    ) is True
    assert passes_price(
        waxpeer_entry(min_price=0, steam_price=50), 1.0
    ) is False
    assert passes_price(waxpeer_entry(min_price=0, steam_price=0), 0.0) is True


def test_build_metadata_map_keeps_only_skins() -> None:
    bymykel = [
        {
            "market_hash_name": "AK-47 | Redline (Field-Tested)",
            "category": {"name": "Rifles"},
            "rarity": {"name": "Classified"},
            "image": "img",
        },
        {
            "market_hash_name": "Sticker | Crown (Foil)",
            "category": {"name": "Stickers"},
            "rarity": {"name": "Exotic"},
            "image": "img2",
        },
    ]

    exact, normalized = build_metadata_map(bymykel)

    assert "AK-47 | Redline (Field-Tested)" in exact
    assert "Sticker | Crown (Foil)" not in exact
    assert normalized["ak-47 | redline (field-tested)"]["rarity"] == "Classified"


def test_is_skin_accepts_waxpeer_type_and_rejects_sticker() -> None:
    rifle = waxpeer_entry(type_="Rifle")
    sticker = waxpeer_entry(type_="Sticker")

    assert is_skin(rifle, None) is True
    assert is_skin(sticker, None) is False


def test_item_group_detects_knife_gloves_and_skin() -> None:
    assert item_group(waxpeer_entry(type_="Knife"), None) == "knife"
    assert item_group(waxpeer_entry(type_="Gloves"), None) == "gloves"
    assert item_group(waxpeer_entry(type_="Rifle"), None) == "skin"


def test_build_record_parses_weapon_and_exterior() -> None:
    entry = waxpeer_entry(
        type_="Rifle",
        rarity="Classified",
        img="https://example.com/ak.png",
    )

    record = build_record("AK-47 | Redline (Field-Tested)", entry, None)

    assert record is not None
    assert record["weapon"] == "AK-47"
    assert record["skin_name"] == "Redline"
    assert record["exterior"] == "Field-Tested"
    assert record["search_name"] == "ak-47 | redline (field-tested) ft"
    assert record["rarity"] == "Classified"
    assert record["popularity_rank"] == 0
