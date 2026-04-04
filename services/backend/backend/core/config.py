from pydantic import Field
from shared.config import BaseConfig


class BackendConfig(BaseConfig):
    jwt_secret_key: str = Field(default="change-me-in-production", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(default=30, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    jwt_refresh_token_expire_days: int = Field(default=7, alias="JWT_REFRESH_TOKEN_EXPIRE_DAYS")

    smtp_host: str = Field(default="smtp.yandex.ru", alias="SMTP_HOST")
    smtp_port: int = Field(default=465, alias="SMTP_PORT")
    smtp_user: str = Field(default="", alias="SMTP_USER")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="", alias="SMTP_FROM_EMAIL")
    smtp_use_ssl: bool = Field(default=True, alias="SMTP_USE_SSL")
    smtp_use_tls: bool = Field(default=False, alias="SMTP_USE_TLS")

    frontend_url: str = Field(default="http://localhost:3000", alias="FRONTEND_URL")

    dadata_api_key: str = Field(default="", alias="DADATA_API_KEY")
    gigachat_api_key: str = Field(default="", alias="GIGACHAT_API_KEY")
    gigachat_model: str = Field(default="GigaChat-2-Max", alias="GIGACHAT_MODEL")
    gigachat_scope: str = Field(default="GIGACHAT_API_CORP", alias="GIGACHAT_SCOPE")


settings = BackendConfig()
