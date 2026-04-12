from functools import lru_cache
from pydantic import Field
from shared.config import BaseConfig


class AnalysisConfig(BaseConfig):
    service_name: str = Field(default="analysis", alias="SERVICE_NAME")
    kafka_consumer_group: str = Field(default="analysis-group", alias="KAFKA_CONSUMER_GROUP")
    kafka_consumer_batch_size: int = Field(default=100, alias="KAFKA_CONSUMER_BATCH_SIZE")
    kafka_consumer_timeout_ms: int = Field(default=5000, alias="KAFKA_CONSUMER_TIMEOUT_MS")

    ner_model_path: str = Field(
        default="/models/ner_model/1/model.onnx",
        alias="NER_MODEL_PATH",
    )
    gigachat_api_key: str = Field(default="", alias="GIGACHAT_API_KEY")
    gigachat_model: str = Field(default="GigaChat-2-Max", alias="GIGACHAT_MODEL")
    gigachat_concurrency: int = Field(default=2, alias="GIGACHAT_CONCURRENCY")
    gigachat_chunk_size: int = Field(default=30, alias="GIGACHAT_CHUNK_SIZE")

    linker_poll_interval_sec: int = Field(default=30, alias="LINKER_POLL_INTERVAL_SEC")
    linker_batch_size: int = Field(default=50, alias="LINKER_BATCH_SIZE")
    linker_fuzzy_threshold: int = Field(default=82, alias="LINKER_FUZZY_THRESHOLD")
    linker_confidence_fuzzy: float = Field(default=0.80, alias="LINKER_CONFIDENCE_FUZZY")
    linker_confidence_gigachat: float = Field(default=0.90, alias="LINKER_CONFIDENCE_GIGACHAT")
    linker_company_cache_ttl: int = Field(default=300, alias="LINKER_COMPANY_CACHE_TTL")

    # Sentiment
    sentiment_model_path: str = Field(
        default="/models/sentiment_model/1/model.onnx",
        alias="SENTIMENT_MODEL_PATH",
    )
    sentiment_poll_interval_sec: int = Field(default=30, alias="SENTIMENT_POLL_INTERVAL_SEC")
    sentiment_batch_size: int = Field(default=50, alias="SENTIMENT_BATCH_SIZE")
    sentiment_gigachat_threshold: float = Field(default=0.60, alias="SENTIMENT_GIGACHAT_THRESHOLD")
    sentiment_gigachat_chunk_size: int = Field(default=20, alias="SENTIMENT_GIGACHAT_CHUNK_SIZE")

    # Score Calculator
    score_poll_interval_sec: int = Field(default=60, alias="SCORE_POLL_INTERVAL_SEC")
    score_window_days: int = Field(default=30, alias="SCORE_WINDOW_DAYS")


@lru_cache
def get_config() -> AnalysisConfig:
    return AnalysisConfig()
