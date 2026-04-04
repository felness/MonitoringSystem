from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from alerting.api.v1.notifications import router as notifications_router
from alerting.core.config import get_config
from alerting.core.dependencies import get_session_factory, init_db
from alerting.workers.alert_detector import AlertDetector
from shared.db.session import build_engine, build_session_factory
from shared.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)

_detector: AlertDetector | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _detector
    config = get_config()
    engine = build_engine(config.database_url, config.db_pool_size, config.db_max_overflow)
    factory = build_session_factory(engine)
    init_db(engine, factory)
    logger.info("alerting_starting")

    _detector = AlertDetector(factory, poll_interval=config.alert_poll_interval_sec)
    await _detector.start()

    yield

    await _detector.stop()
    await engine.dispose()
    logger.info("alerting_stopping")


app = FastAPI(title="Reputation Monitor — alerting", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(notifications_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "alerting"}
