import pytest

from scripts.seed_catalog import normalize_item


def valid_item(**overrides: object) -> dict[str, object]:
    item: dict[str, object] = {
        "market_hash_name": "AK-47 | Redline (Field-Tested)",
        "search_name": "ak-47 redline (field-tested) ft",
        "weapon": "AK-47",
        "stattrak": False,
        "souvenir": False,
    }
    item.update(overrides)
    return item


def test_normalize_item_preserves_boolean_flags() -> None:
    row = normalize_item(
        valid_item(stattrak=True, souvenir=False),
        fallback_rank=1,
    )

    assert row["stattrak"] is True
    assert row["souvenir"] is False


@pytest.mark.parametrize("value", ["false", "0", 0, 1])
def test_normalize_item_rejects_non_boolean_flags(value: object) -> None:
    with pytest.raises(RuntimeError, match="stattrak.*true или false"):
        normalize_item(valid_item(stattrak=value), fallback_rank=1)


def test_normalize_item_defaults_missing_flags_to_false() -> None:
    item = valid_item()
    item.pop("stattrak")
    item.pop("souvenir")

    row = normalize_item(item, fallback_rank=1)

    assert row["stattrak"] is False
    assert row["souvenir"] is False
