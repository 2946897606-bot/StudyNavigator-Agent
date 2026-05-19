import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.item import Item
from app.schemas.item import ItemCreate, ItemUpdate


async def get_items(db: AsyncSession, skip: int = 0, limit: int = 100) -> list[Item]:
    result = await db.execute(select(Item).offset(skip).limit(limit).order_by(Item.created_at.desc()))
    return list(result.scalars().all())


async def get_item(db: AsyncSession, item_id: uuid.UUID) -> Item | None:
    result = await db.execute(select(Item).where(Item.id == item_id))
    return result.scalar_one_or_none()


async def create_item(db: AsyncSession, data: ItemCreate) -> Item:
    item = Item(name=data.name, description=data.description)
    db.add(item)
    await db.flush()
    await db.refresh(item)
    return item


async def update_item(db: AsyncSession, item: Item, data: ItemUpdate) -> Item:
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(item, key, value)
    await db.flush()
    await db.refresh(item)
    return item


async def delete_item(db: AsyncSession, item: Item) -> None:
    await db.delete(item)
    await db.flush()
