from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from shared.db.models import NewsItem, RawItem, Source, SourceFetchRun


class SourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_active(self, source_type: str | None = None) -> list[Source]:
        q = select(Source).where(Source.is_active.is_(True))
        if source_type:
            q = q.where(Source.type == source_type)
        return list((await self._s.execute(q)).scalars().all())

    async def get(self, source_id: int) -> Source | None:
        return (
            await self._s.execute(select(Source).where(Source.id == source_id))
        ).scalar_one_or_none()

    async def update_config(self, source_id: int, patch: dict[str, Any]) -> None:
        """Обновляет отдельные ключи в source.config (JSONB merge)."""
        source = await self.get(source_id)
        if source is None:
            return
        cfg = dict(source.config or {})
        cfg.update(patch)
        await self._s.execute(
            update(Source).where(Source.id == source_id).values(config=cfg)
        )


class FetchRunRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def start(self, source_id: int) -> SourceFetchRun:
        run = SourceFetchRun(
            source_id=source_id,
            started_at=datetime.now(timezone.utc),
            status="running",
            stats={},
        )
        self._s.add(run)
        await self._s.flush()
        return run

    async def finish(
        self,
        run_id: int,
        *,
        status: str,
        stats: dict[str, Any],
        error: str | None = None,
    ) -> None:
        await self._s.execute(
            update(SourceFetchRun)
            .where(SourceFetchRun.id == run_id)
            .values(
                finished_at=datetime.now(timezone.utc),
                status=status,
                stats=stats,
                error=error,
            )
        )


class RawItemRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def upsert(
        self,
        *,
        source_id: int,
        external_id: str | None,
        url: str | None,
        fetched_at: datetime,
        payload: dict[str, Any],
        content: bytes | None,
        http_status: int | None,
        checksum: str | None,
    ) -> tuple[RawItem, bool]:
        values: dict[str, Any] = {
            "source_id": source_id,
            "fetched_at": fetched_at,
            "payload": payload,
            "content": content,
            "http_status": http_status,
            "checksum": checksum,
        }
        if external_id is not None:
            values["external_id"] = external_id
        if url is not None:
            values["url"] = url

        stmt = (
            pg_insert(RawItem)
            .values(**values)
            .on_conflict_do_nothing()
            .returning(RawItem.id)
        )
        row = (await self._s.execute(stmt)).fetchone()

        if row is None:
            q = select(RawItem).where(RawItem.source_id == source_id)
            if external_id is not None:
                q = q.where(RawItem.external_id == external_id)
            elif url is not None:
                q = q.where(RawItem.url == url)
            existing = (await self._s.execute(q)).scalar_one()
            return existing, False

        created = await self._s.get(RawItem, row[0])
        return created, True  # type: ignore[return-value]


class NewsItemRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def find_by_url_hash(self, url_hash: str) -> NewsItem | None:
        return (
            await self._s.execute(
                select(NewsItem).where(NewsItem.url_hash == url_hash)
            )
        ).scalar_one_or_none()

    async def find_by_text_hash(self, text_hash: str) -> NewsItem | None:
        return (
            await self._s.execute(
                select(NewsItem).where(NewsItem.text_hash == text_hash)
            )
        ).scalar_one_or_none()

    async def create(
        self,
        *,
        source_id: int,
        raw_item_id: int | None,
        url: str | None,
        canonical_url: str | None,
        title: str | None,
        text: str,
        lang: str | None,
        author: str | None,
        published_at: datetime | None,
        url_hash: str | None,
        text_hash: str | None,
        simhash: int | None,
    ) -> NewsItem:
        item = NewsItem(
            source_id=source_id,
            raw_item_id=raw_item_id,
            url=url,
            canonical_url=canonical_url,
            title=title,
            text=text,
            lang=lang,
            author=author,
            published_at=published_at,
            url_hash=url_hash,
            text_hash=text_hash,
            simhash=simhash,
        )
        self._s.add(item)
        await self._s.flush()
        return item
