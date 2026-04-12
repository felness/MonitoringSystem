from functools import lru_cache
from pydantic import Field
from shared.config import BaseConfig


class ParsingConfig(BaseConfig):
    service_name: str = Field(default="parsing", alias="SERVICE_NAME")

    # Telegram
    telegram_api_id: int = Field(alias="TELEGRAM_API_ID")
    telegram_api_hash: str = Field(alias="TELEGRAM_API_HASH")
    telegram_session_name: str = Field(default="rm_parsing", alias="TELEGRAM_SESSION_NAME")
    telegram_phone: str | None = Field(default=None, alias="TELEGRAM_PHONE")

    # HTTP scraper
    scraper_timeout_sec: int = Field(default=30, alias="SCRAPER_TIMEOUT_SEC")
    scraper_max_retries: int = Field(default=3, alias="SCRAPER_MAX_RETRIES")
    scraper_user_agent: str = Field(
        default="Mozilla/5.0 (compatible; ReputationBot/1.0)",
        alias="SCRAPER_USER_AGENT",
    )

    # Kafka
    kafka_parsed_news_batch_size: int = Field(default=100, alias="KAFKA_PARSED_NEWS_BATCH_SIZE")

    # Scheduler
    scheduler_sync_interval_sec: int = Field(default=120, alias="SCHEDULER_SYNC_INTERVAL_SEC")


@lru_cache
def get_config() -> ParsingConfig:
    return ParsingConfig()  # type: ignore[call-arg]
