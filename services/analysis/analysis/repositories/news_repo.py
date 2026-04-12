from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import NewsItem


class NewsItemRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def get_by_ids(self, ids: list[int]) -> list[NewsItem]:
        if not ids:
            return []
        result = await self._db.execute(
            select(NewsItem)
            .where(NewsItem.id.in_(ids))
            .where(NewsItem.is_deleted == False)
        )
        return list(result.scalars().all())

    async def get_by_id(self, news_id: int) -> NewsItem | None:
        result = await self._db.execute(
            select(NewsItem).where(NewsItem.id == news_id)
        )
        return result.scalar_one_or_none()
