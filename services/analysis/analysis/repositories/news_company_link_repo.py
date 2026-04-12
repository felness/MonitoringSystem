from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import NewsCompanyLink


class NewsCompanyLinkRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def bulk_upsert(
        self,
        links: list[dict],
    ) -> int:
        """
        Вставляет связи news_item → company.
        При конфликте (news_item_id, company_id) — пропускает.
        Возвращает количество новых записей.

        Каждый элемент links:
          {news_item_id, company_id, method, confidence, evidence}
        """
        if not links:
            return 0

        stmt = (
            insert(NewsCompanyLink)
            .values(links)
            .on_conflict_do_nothing(constraint="uq_news_company_link")
        )
        result = await self._db.execute(stmt)
        await self._db.commit()
        return result.rowcount
