from functools import lru_cache

from pydantic import Field

from shared.config import BaseConfig


class AlertingConfig(BaseConfig):
    jwt_secret_key: str = Field(default="change-me-in-production", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    alert_poll_interval_sec: int = Field(default=300, alias="ALERT_POLL_INTERVAL_SEC")


@lru_cache
def get_config() -> AlertingConfig:
    return AlertingConfig()
