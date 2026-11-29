from pydantic import BaseModel, ConfigDict


class CatalogItemResponse(BaseModel):
    id: int
    market_hash_name: str
    weapon: str | None
    skin_name: str | None
    exterior: str | None
    rarity: str | None
    stattrak: bool
    souvenir: bool
    image_url: str | None
    steam_url: str | None
    popularity_rank: int

    model_config = ConfigDict(from_attributes=True)
