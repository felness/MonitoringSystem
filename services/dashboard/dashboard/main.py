from contextlib import asynccontextmanager
from fastapi import FastAPI
from shared.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("dashboard_starting")
    # TODO: init DB, Kafka, etc.
    yield
    logger.info("dashboard_stopping")


app = FastAPI(title="Reputation Monitor — dashboard", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "dashboard"}
