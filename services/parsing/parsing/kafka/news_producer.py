"""
NewsProducer — накапливает id свежих NewsItem и сбрасывает батч в Kafka
когда накоплено BATCH_SIZE штук (или при явном flush()).

Использование:
    producer = NewsProducer(kafka_producer, batch_size=100)
    await producer.push(news_item_id)   # вызывается из FetchService
    await producer.flush()              # при остановке сервиса
"""
from __future__ import annotations

from datetime import datetime, timezone

from shared.kafka.producer import KafkaProducer
from shared.kafka.topics import ParsedNewsBatch, Topics
from shared.logging import get_logger

logger = get_logger(__name__)


class NewsProducer:
    def __init__(self, producer: KafkaProducer, batch_size: int = 100) -> None:
        self._producer = producer
        self._batch_size = batch_size
        self._buffer: list[int] = []

    async def push(self, news_item_id: int) -> None:
        """Добавить id в буфер. Автоматически сбросить если набрали batch_size."""
        self._buffer.append(news_item_id)
        if len(self._buffer) >= self._batch_size:
            await self._send()

    async def flush(self) -> None:
        """Принудительно сбросить остаток буфера (при shutdown)."""
        if self._buffer:
            await self._send()

    async def _send(self) -> None:
        if not self._buffer:
            return

        batch = ParsedNewsBatch(
            news_item_ids=list(self._buffer),
            batch_size=len(self._buffer),
            produced_at=datetime.now(timezone.utc),
        )
        try:
            await self._producer.send(
                topic=Topics.PARSED_NEWS,
                value=batch,
                key="batch",
            )
            logger.info("kafka_batch_sent", count=len(self._buffer), topic=Topics.PARSED_NEWS)
        except Exception as exc:
            logger.error("kafka_batch_failed", error=str(exc))
            raise
        finally:
            self._buffer.clear()
