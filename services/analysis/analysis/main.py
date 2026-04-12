from contextlib import asynccontextmanager

from fastapi import FastAPI

from analysis.config import get_config
from analysis.ner.client import NerClient
from analysis.sentiment.client import SentimentClient
from analysis.workers.company_linker import CompanyLinker
from analysis.workers.news_consumer import NewsConsumerWorker
from analysis.workers.score_calculator import ScoreCalculator
from analysis.workers.sentiment_worker import SentimentWorker
from shared.db.session import build_engine, build_session_factory
from shared.kafka.consumer import KafkaConsumer
from shared.kafka.topics import Topics
from shared.logging import get_logger, setup_logging

cfg = get_config()
setup_logging(log_level=cfg.log_level, environment=cfg.environment)
logger = get_logger(__name__)

_worker: NewsConsumerWorker | None = None
_ner: NerClient | None = None
_linker: CompanyLinker | None = None
_sentiment_worker: SentimentWorker | None = None
_score_calculator: ScoreCalculator | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _worker, _ner, _sentiment_worker, _score_calculator

    logger.info("analysis_starting")

    engine = build_engine(
        cfg.database_url,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        echo=False,
    )
    session_factory = build_session_factory(engine)

    _ner = NerClient(model_path=cfg.ner_model_path)
    await _ner.setup()

    consumer = KafkaConsumer(
        topic=Topics.PARSED_NEWS,
        group_id=cfg.kafka_consumer_group,
        bootstrap_servers=cfg.kafka_bootstrap_servers,
        auto_offset_reset="earliest",
    )

    _worker = NewsConsumerWorker(consumer, session_factory, ner_client=_ner)
    await _worker.start()

    _linker = CompanyLinker(
        session_factory=session_factory,
        gigachat_api_key=cfg.gigachat_api_key,
        gigachat_model=cfg.gigachat_model,
        gigachat_concurrency=cfg.gigachat_concurrency,
        gigachat_chunk_size=cfg.gigachat_chunk_size,
        poll_interval=cfg.linker_poll_interval_sec,
        batch_size=cfg.linker_batch_size,
        fuzzy_threshold=cfg.linker_fuzzy_threshold,
        confidence_fuzzy=cfg.linker_confidence_fuzzy,
        confidence_gigachat=cfg.linker_confidence_gigachat,
        company_cache_ttl=cfg.linker_company_cache_ttl,
    )
    await _linker.start()

    _sentiment_client = SentimentClient(model_path=cfg.sentiment_model_path)
    await _sentiment_client.setup()

    _sentiment_worker = SentimentWorker(
        session_factory=session_factory,
        sentiment_client=_sentiment_client,
        gigachat_api_key=cfg.gigachat_api_key,
        gigachat_model=cfg.gigachat_model,
        gigachat_concurrency=cfg.gigachat_concurrency,
        gigachat_chunk_size=cfg.sentiment_gigachat_chunk_size,
        poll_interval=cfg.sentiment_poll_interval_sec,
        batch_size=cfg.sentiment_batch_size,
        gigachat_threshold=cfg.sentiment_gigachat_threshold,
    )
    await _sentiment_worker.start()

    _score_calculator = ScoreCalculator(
        session_factory=session_factory,
        poll_interval=cfg.score_poll_interval_sec,
        window_days=cfg.score_window_days,
    )
    await _score_calculator.start()

    logger.info("analysis_started")
    yield

    logger.info("analysis_stopping")
    if _score_calculator:
        await _score_calculator.stop()
    if _sentiment_worker:
        await _sentiment_worker.stop()
    if _worker:
        await _worker.stop()
    if _linker:
        await _linker.stop()
    if _ner:
        await _ner.close()
    await engine.dispose()
    logger.info("analysis_stopped")


app = FastAPI(title="Reputation Monitor — analysis", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "analysis"}
