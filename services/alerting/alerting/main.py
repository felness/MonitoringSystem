from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from alerting.api.v1.notifications import router as notifications_router
from alerting.api.v1.ws import router as ws_router
from alerting.channels.email import EmailChannel
from alerting.core.config import get_config
from alerting.core.dependencies import get_session_factory, init_db
from alerting.workers.alert_detector import AlertDetector
from alerting.ws_manager import ws_manager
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

    email_channel = EmailChannel(
        smtp_host=config.smtp_host,
        smtp_port=config.smtp_port,
        smtp_use_tls=config.smtp_use_tls,
        smtp_user=config.smtp_user,
        smtp_password=config.smtp_password,
        smtp_from_email=config.smtp_from_email,
        smtp_from_name=config.smtp_from_name,
    )

    _detector = AlertDetector(
        factory,
        poll_interval=config.alert_poll_interval_sec,
        email_channel=email_channel,
        ws_manager=ws_manager,
    )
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
app.include_router(ws_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "alerting"}
