import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Any

from aiokafka import AIOKafkaConsumer
from pydantic import BaseModel

from shared.logging import get_logger

logger = get_logger(__name__)


class KafkaConsumer:
    def __init__(
        self,
        topic: str,
        group_id: str,
        bootstrap_servers: str,
        auto_offset_reset: str = "earliest",
    ) -> None:
        self._topic = topic
        self._group_id = group_id
        self._servers = bootstrap_servers
        self._auto_offset_reset = auto_offset_reset
        self._consumer: AIOKafkaConsumer | None = None

    async def start(self) -> None:
        self._consumer = AIOKafkaConsumer(
            self._topic,
            bootstrap_servers=self._servers,
            group_id=self._group_id,
            auto_offset_reset=self._auto_offset_reset,
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
            enable_auto_commit=False,   # ручной коммит после обработки
        )
        await self._consumer.start()
        logger.info("kafka_consumer_started", topic=self._topic, group=self._group_id)

    async def stop(self) -> None:
        if self._consumer:
            await self._consumer.stop()
            logger.info("kafka_consumer_stopped", topic=self._topic)

    async def messages(self) -> AsyncGenerator[dict[str, Any], None]:
        """Итерируем сообщения по одному, коммитим после каждого."""
        if self._consumer is None:
            raise RuntimeError("KafkaConsumer not started")
        async for msg in self._consumer:
            yield msg.value
            await self._consumer.commit()

    async def message_batches(
        self,
        batch_size: int = 100,
        timeout_ms: int = 5_000,
    ) -> AsyncGenerator[list[dict[str, Any]], None]:
        """
        Собираем сообщения в батч по batch_size или по таймауту timeout_ms.
        Используется в analysis для получения пачек от parsing.
        """
        if self._consumer is None:
            raise RuntimeError("KafkaConsumer not started")

        while True:
            batch: list[dict[str, Any]] = []
            try:
                records = await asyncio.wait_for(
                    self._consumer.getmany(max_records=batch_size),
                    timeout=timeout_ms / 1000,
                )
                for tp_records in records.values():
                    for msg in tp_records:
                        batch.append(msg.value)
            except asyncio.TimeoutError:
                pass

            if batch:
                yield batch
                await self._consumer.commit()
