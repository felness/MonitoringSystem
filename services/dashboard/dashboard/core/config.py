from functools import lru_cache

from pydantic import Field

from shared.config import BaseConfig


class DashboardConfig(BaseConfig):
    jwt_secret_key: str = Field(default="change-me-in-production", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")


@lru_cache
def get_config() -> DashboardConfig:
    return DashboardConfig()
