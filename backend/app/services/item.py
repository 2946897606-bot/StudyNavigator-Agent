import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.crud.item import create_item, delete_item, get_item, get_items, update_item
from app.schemas.item import ItemCreate, ItemResponse, ItemUpdate


async def list_items(db: AsyncSession, skip: int = 0, limit: int = 100) -> list[ItemResponse]:
    items = await get_items(db, skip=skip, limit=limit)
    return [ItemResponse.model_validate(item) for item in items]


async def get_item_by_id(db: AsyncSession, item_id: uuid.UUID) -> ItemResponse | None:
    item = await get_item(db, item_id)
    if item is None:
        return None
    return ItemResponse.model_validate(item)


async def create_new_item(db: AsyncSession, data: ItemCreate) -> ItemResponse:
    item = await create_item(db, data)
    return ItemResponse.model_validate(item)


async def update_existing_item(db: AsyncSession, item_id: uuid.UUID, data: ItemUpdate) -> ItemResponse | None:
    item = await get_item(db, item_id)
    if item is None:
        return None
    updated = await update_item(db, item, data)
    return ItemResponse.model_validate(updated)


async def remove_item(db: AsyncSession, item_id: uuid.UUID) -> bool:
    item = await get_item(db, item_id)
    if item is None:
        return False
    await delete_item(db, item)
    return True
