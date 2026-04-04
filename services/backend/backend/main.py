from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.v1.alert_settings import router as alert_settings_router
from backend.api.v1.auth import router as auth_router
from backend.api.v1.companies import router as companies_router
from backend.api.v1.monitoring import router as monitoring_router
from backend.core.config import settings
from backend.core.dependencies import init_db
from shared.db.session import build_engine, build_session_factory
from shared.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("backend_starting")
    engine = build_engine(settings.database_url, settings.db_pool_size, settings.db_max_overflow)
    factory = build_session_factory(engine)
    init_db(engine, factory)
    logger.info("database_initialized")
    yield
    await engine.dispose()
    logger.info("backend_stopping")


app = FastAPI(title="Reputation Monitor — backend", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(companies_router, prefix="/api/v1")
app.include_router(monitoring_router, prefix="/api/v1")
app.include_router(alert_settings_router, prefix="/api/v1")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "backend"}
