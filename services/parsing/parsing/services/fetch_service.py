"""
FetchService — оркестрирует один цикл сбора для источника.

Flow:
  1. Открыть SourceFetchRun (status=running)
  2. Инстанцировать парсер через registry
  3. parser.fetch() → list[ParsedItem]
  4. Для каждого item:
       a. upsert RawItem       — дедупликация по (source_id, external_id | url)
       b. если новый → NewsItem — дедупликация по url_hash, затем text_hash
       c. id нового NewsItem → NewsProducer.push()
  5. Закрыть SourceFetchRun (status=success|error + stats)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from parsing.kafka.news_producer import NewsProducer
from parsing.parsers.base import ParsedItem
from parsing.parsers.registry import get_parser
from parsing.repositories.parsing_repos import (
    FetchRunRepository,
    NewsItemRepository,
    RawItemRepository,
    SourceRepository,
)
from shared.db.session import db_session
from shared.hashing import (
    content_checksum,
    simple_simhash,
    text_hash as make_text_hash,
    url_hash as make_url_hash,
)
from shared.logging import get_logger

logger = get_logger(__name__)


class FetchService:
    def __init__(self, session_factory, news_producer: NewsProducer) -> None:
        self._factory = session_factory
        self._producer = news_producer

    async def run_source(self, source_id: int) -> dict[str, Any]:
        """Выполнить полный цикл сбора. Возвращает stats."""

        async with db_session(self._factory) as session:
            source = await SourceRepository(session).get(source_id)
            if source is None:
                logger.error("source_not_found", source_id=source_id)
                return {}
            if not source.is_active:
                logger.info("source_inactive", source_id=source_id)
                return {}
            run = await FetchRunRepository(session).start(source_id)
            source_type = source.type
            source_config = dict(source.config)

        stats: dict[str, Any] = {
            "fetched": 0,
            "raw_created": 0,
            "raw_skipped": 0,
            "news_created": 0,
            "news_skipped": 0,
        }
        error_msg: str | None = None

        parser = get_parser(source_type, source_id, source_config)
        try:
            items: list[ParsedItem] = await parser.fetch()
            stats["fetched"] = len(items)

            for item in items:
                try:
                    await self._persist(source_id, item, stats)
                except Exception as exc:
                    logger.warning(
                        "item_persist_failed",
                        source_id=source_id,
                        url=item.url,
                        error=str(exc),
                    )

            run_status = "success"
        except Exception as exc:
            logger.error("fetch_failed", source_id=source_id, error=str(exc), exc_info=True)
            error_msg = str(exc)
            run_status = "error"
        finally:
            await parser.close()

        async with db_session(self._factory) as session:
            await FetchRunRepository(session).finish(
                run.id, status=run_status, stats=stats, error=error_msg
            )
            # Сохраняем обновления конфига парсера (например, min_id для Telegram)
            if parser.config_updates:
                await SourceRepository(session).update_config(source_id, parser.config_updates)
                logger.info("source_config_updated", source_id=source_id, updates=parser.config_updates)

        logger.info("fetch_done", source_id=source_id, status=run_status, **stats)
        return stats

    async def _persist(
        self, source_id: int, item: ParsedItem, stats: dict[str, Any]
    ) -> None:
        checksum = content_checksum(item.raw_content) if item.raw_content else None
        u_hash = make_url_hash(item.url) if item.url else None
        t_hash = make_text_hash(item.text) if item.text else None
        sim = simple_simhash(item.text) if item.text else None

        async with db_session(self._factory) as session:
            raw_repo = RawItemRepository(session)
            news_repo = NewsItemRepository(session)

            # 1. Upsert RawItem
            raw_item, created = await raw_repo.upsert(
                source_id=source_id,
                external_id=item.external_id,
                url=item.url,
                fetched_at=datetime.now(timezone.utc),
                payload=item.raw_payload,
                content=item.raw_content,
                http_status=item.http_status,
                checksum=checksum,
            )
            if not created:
                stats["raw_skipped"] += 1
                return
            stats["raw_created"] += 1

            # 2. Dedup по url_hash
            if u_hash and await news_repo.find_by_url_hash(u_hash):
                stats["news_skipped"] += 1
                return

            # 3. Dedup по text_hash
            if t_hash and await news_repo.find_by_text_hash(t_hash):
                stats["news_skipped"] += 1
                return

            # 4. Создать NewsItem
            news = await news_repo.create(
                source_id=source_id,
                raw_item_id=raw_item.id,
                url=item.url,
                canonical_url=item.url,
                title=item.title,
                text=item.text,
                lang=item.lang,
                author=item.author,
                published_at=item.published_at,
                url_hash=u_hash,
                text_hash=t_hash,
                simhash=sim,
            )
            stats["news_created"] += 1

        # 5. Отправить id в Kafka буфер
        await self._producer.push(news.id)
