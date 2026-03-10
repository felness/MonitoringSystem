from contextlib import asynccontextmanager
from fastapi import FastAPI
from shared.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("analysis_starting")
    # TODO: init DB, Kafka, etc.
    yield
    logger.info("analysis_stopping")


app = FastAPI(title="Reputation Monitor — analysis", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "analysis"}
