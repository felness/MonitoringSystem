"""
NewsConsumer — вычитывает батчи из топика parsed_news,
достаёт тексты новостей из PostgreSQL, прогоняет через NER,
матчит найденные организации с таблицей company и сохраняет
связи в news_company_link.
"""
from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker

from analysis.ner.client import NerClient
from analysis.repositories.news_ner_result_repo import NewsNerResultRepository
from analysis.repositories.news_repo import NewsItemRepository
from shared.kafka.consumer import KafkaConsumer
from shared.kafka.topics import ParsedNewsBatch
from shared.logging import get_logger

logger = get_logger(__name__)

_NER_METHOD = "ner"


class NewsConsumerWorker:
    def __init__(
        self,
        consumer: KafkaConsumer,
        session_factory: async_sessionmaker,
        ner_client: NerClient | None = None,
    ) -> None:
        self._consumer = consumer
        self._factory = session_factory
        self._ner = ner_client
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        await self._consumer.start()
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="news-consumer")
        logger.info("news_consumer_started")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self._consumer.stop()
        logger.info("news_consumer_stopped")

    async def _loop(self) -> None:
        async for raw_messages in self._consumer.messages():
            if not self._running:
                break
            try:
                await self._handle(raw_messages)
            except Exception:
                logger.error("consumer_handle_error", exc_info=True)

    async def _handle(self, raw: dict) -> None:
        try:
            batch = ParsedNewsBatch(**raw)
        except Exception:
            logger.warning("invalid_message", raw=raw)
            return

        ids = batch.news_item_ids
        logger.info("batch_received", count=len(ids), produced_at=str(batch.produced_at))

        async with self._factory() as session:
            repo = NewsItemRepository(session)
            news_items = await repo.get_by_ids(ids)

        logger.info("news_loaded", requested=len(ids), found=len(news_items))

        if not news_items or self._ner is None:
            return

        # ── NER ────────────────────────────────────────────────────────
        texts = [item.text for item in news_items]
        try:
            org_lists = await self._ner.predict_batch(texts)
        except Exception:
            logger.error("ner_predict_failed", exc_info=True)
            return

        # ── Сохранение NER-результатов (всегда) ───────────────────────
        ner_rows = [
            {
                "news_item_id": item.id,
                "entities":     orgs,
                "model":        _NER_METHOD,
            }
            for item, orgs in zip(news_items, org_lists)
        ]
        async with self._factory() as session:
            ner_repo = NewsNerResultRepository(session)
            ner_saved = await ner_repo.bulk_upsert(ner_rows)
        logger.info("ner_results_saved", saved=ner_saved, total=len(ner_rows))

        for item, orgs in zip(news_items, org_lists):
            if orgs:
                logger.info(
                    "ner_result",
                    id=item.id,
                    title=(item.title or "")[:80],
                    orgs=orgs,
                )
