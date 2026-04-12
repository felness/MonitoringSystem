from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from dashboard.api.v1.dashboard import router as dashboard_router
from dashboard.core.config import get_config
from dashboard.core.dependencies import init_db
from shared.db.session import build_engine, build_session_factory
from shared.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("dashboard_starting")
    config = get_config()
    engine = build_engine(config.database_url, config.db_pool_size, config.db_max_overflow)
    factory = build_session_factory(engine)
    init_db(engine, factory)
    logger.info("database_initialized")
    yield
    await engine.dispose()
    logger.info("dashboard_stopping")


app = FastAPI(title="Reputation Monitor — dashboard", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "dashboard"}
