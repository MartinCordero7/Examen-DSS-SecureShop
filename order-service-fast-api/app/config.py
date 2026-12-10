from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    DB_HOST: str
    DB_PORT: int = Field(default=5432, ge=1, le=65535)
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: SecretStr
    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
        )


class Settings(DatabaseSettings):
    USER_SERVICE_URL: AnyHttpUrl = "https://127.0.0.1:3001"
    PRODUCT_SERVICE_URL: AnyHttpUrl = "https://127.0.0.1:8000"
    IDENTITY_ORDER_TOKEN: SecretStr = Field(min_length=43, max_length=128, exclude=True)
    TLS_CA_FILE: str | None = None
    ORDER_READ_TOKEN: SecretStr = Field(min_length=43, max_length=128, exclude=True)
    ORDER_RESERVE_TOKEN: SecretStr = Field(min_length=43, max_length=128, exclude=True)
    ORDER_CONFIRM_TOKEN: SecretStr = Field(min_length=43, max_length=128, exclude=True)
    ORDER_RELEASE_TOKEN: SecretStr = Field(min_length=43, max_length=128, exclude=True)
    ENABLE_DOCS: bool = False
    APP_ENV: str = "production"

    @field_validator("USER_SERVICE_URL", "PRODUCT_SERVICE_URL")
    @classmethod
    def verified_transport(cls, value):
        if value.scheme != "https":
            raise ValueError("Se requiere HTTPS para las llamadas internas")
        return value
