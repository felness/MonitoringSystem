from contextlib import asynccontextmanager

from fastapi import FastAPI

from parsing.config import get_config
from parsing.kafka.news_producer import NewsProducer
from parsing.parsers.telegram.telegram_parser import disconnect_tg_client
from parsing.scheduler.scheduler import FetchScheduler
from parsing.services.fetch_service import FetchService
from shared.db.session import build_engine, build_session_factory
from shared.kafka.producer import KafkaProducer
from shared.logging import get_logger, setup_logging

cfg = get_config()
setup_logging(log_level=cfg.log_level, environment=cfg.environment)
logger = get_logger(__name__)

_scheduler: FetchScheduler | None = None
_kafka_producer: KafkaProducer | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler, _kafka_producer

    engine = build_engine(
        cfg.database_url,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        echo=(cfg.environment == "development"),
    )
    session_factory = build_session_factory(engine)

    _kafka_producer = KafkaProducer(cfg.kafka_bootstrap_servers)
    await _kafka_producer.start()

    news_producer = NewsProducer(_kafka_producer, batch_size=cfg.kafka_parsed_news_batch_size)
    fetch_service = FetchService(session_factory, news_producer)

    _scheduler = FetchScheduler(
        session_factory,
        fetch_service,
        sync_interval_sec=cfg.scheduler_sync_interval_sec,
    )
    await _scheduler.start()
    logger.info("parsing_service_started")

    yield

    logger.info("parsing_service_stopping")
    await _scheduler.stop()
    await news_producer.flush()
    await _kafka_producer.stop()
    await disconnect_tg_client()
    await engine.dispose()


app = FastAPI(title="Reputation Monitor — Parsing", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "parsing"}


@app.get("/scheduler/jobs")
async def list_jobs() -> dict:
    if _scheduler is None:
        return {"jobs": []}
    return {
        "jobs": [
            {"id": j.id, "next_run": str(j.next_run_time), "trigger": str(j.trigger)}
            for j in _scheduler._scheduler.get_jobs()
        ]
    }
