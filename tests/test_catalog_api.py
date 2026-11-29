from src.database.models import CatalogItem


async def test_popular_catalog_is_public_cached_and_sorted(
    client, session_factory
):
    async with session_factory() as session:
        session.add_all(
            [
                CatalogItem(
                    market_hash_name="Third Item",
                    search_name="third item",
                    weapon="Weapon C",
                    popularity_rank=3,
                ),
                CatalogItem(
                    market_hash_name="First Item",
                    search_name="first item",
                    weapon="Weapon A",
                    skin_name="Skin A",
                    exterior="Factory New",
                    rarity="Covert",
                    stattrak=True,
                    souvenir=False,
                    image_url="https://example.com/image.png",
                    steam_url="https://example.com/steam",
                    popularity_rank=1,
                ),
                CatalogItem(
                    market_hash_name="Unranked Item",
                    search_name="unranked item",
                    weapon="Weapon X",
                    popularity_rank=None,
                ),
                CatalogItem(
                    market_hash_name="Second Item",
                    search_name="second item",
                    weapon="Weapon B",
                    popularity_rank=2,
                ),
            ]
        )
        await session.commit()

    response = await client.get("/catalog/popular")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=86400"
    body = response.json()
    assert [item["market_hash_name"] for item in body] == [
        "First Item",
        "Second Item",
        "Third Item",
    ]
    assert body[0] == {
        "id": body[0]["id"],
        "market_hash_name": "First Item",
        "weapon": "Weapon A",
        "skin_name": "Skin A",
        "exterior": "Factory New",
        "rarity": "Covert",
        "stattrak": True,
        "souvenir": False,
        "image_url": "https://example.com/image.png",
        "steam_url": "https://example.com/steam",
        "popularity_rank": 1,
    }


async def test_popular_catalog_returns_at_most_300_ranked_items(
    client, session_factory
):
    async with session_factory() as session:
        session.add_all(
            CatalogItem(
                market_hash_name=f"Item {rank}",
                search_name=f"item {rank}",
                weapon="Weapon",
                popularity_rank=rank,
            )
            for rank in range(1, 302)
        )
        await session.commit()

    response = await client.get("/catalog/popular")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 300
    assert body[0]["popularity_rank"] == 1
    assert body[-1]["popularity_rank"] == 300


async def test_popular_catalog_is_empty_when_all_items_are_unranked(
    client, session_factory
):
    async with session_factory() as session:
        session.add(
            CatalogItem(
                market_hash_name="Unranked Item",
                search_name="unranked item",
                weapon="Weapon",
                popularity_rank=None,
            )
        )
        await session.commit()

    response = await client.get("/catalog/popular")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=86400"
    assert response.json() == []
