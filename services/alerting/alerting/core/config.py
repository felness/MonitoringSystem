from functools import lru_cache

from pydantic import Field

from shared.config import BaseConfig


class AlertingConfig(BaseConfig):
    jwt_secret_key: str = Field(default="change-me-in-production", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    alert_poll_interval_sec: int = Field(default=300, alias="ALERT_POLL_INTERVAL_SEC")

    # SMTP — email-уведомления
    smtp_host: str = Field(default="smtp-relay.brevo.com", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="alerts@repmonitoring.ru", alias="SMTP_FROM_EMAIL")
    smtp_from_name: str = Field(default="Reputation Monitor", alias="SMTP_FROM_NAME")


@lru_cache
def get_config() -> AlertingConfig:
    return AlertingConfig()
