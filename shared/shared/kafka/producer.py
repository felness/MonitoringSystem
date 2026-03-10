import json
from typing import Any

from aiokafka import AIOKafkaProducer
from pydantic import BaseModel

from shared.logging import get_logger

logger = get_logger(__name__)


class KafkaProducer:
    def __init__(self, bootstrap_servers: str) -> None:
        self._servers = bootstrap_servers
        self._producer: AIOKafkaProducer | None = None

    async def start(self) -> None:
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._servers,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            # Надёжность: ждём подтверждения от всех реплик
            acks="all",
            enable_idempotence=True,
        )
        await self._producer.start()
        logger.info("kafka_producer_started", servers=self._servers)

    async def stop(self) -> None:
        if self._producer:
            await self._producer.stop()
            logger.info("kafka_producer_stopped")

    async def send(
        self,
        topic: str,
        value: BaseModel | dict[str, Any],
        key: str | None = None,
    ) -> None:
        if self._producer is None:
            raise RuntimeError("KafkaProducer not started")

        payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
        await self._producer.send_and_wait(topic, value=payload, key=key)
        logger.debug("kafka_sent", topic=topic, key=key)
