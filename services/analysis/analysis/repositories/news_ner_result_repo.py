from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import NewsNerResult


class NewsNerResultRepository:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def bulk_upsert(self, rows: list[dict]) -> int:
        """
        Сохраняет результаты NER для списка новостей.
        При повторной обработке той же новости — обновляет entities и model.

        Каждый элемент rows: {news_item_id, entities, model}
        """
        if not rows:
            return 0

        stmt = (
            insert(NewsNerResult)
            .values(rows)
            .on_conflict_do_update(
                constraint="uq_news_ner_result_news_item",
                set_={
                    "entities": insert(NewsNerResult).excluded.entities,
                    "model":    insert(NewsNerResult).excluded.model,
                },
            )
        )
        result = await self._db.execute(stmt)
        await self._db.commit()
        return result.rowcount
