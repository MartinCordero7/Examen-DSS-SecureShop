from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", case_sensitive=True, extra="ignore", hide_input_in_errors=True,
    )

    APP_NAME: str = "product-service"
    APP_VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    APP_ENV: str = "production"
    ENABLE_DOCS: bool = False
    ENABLE_SEED: bool = False

    DB_HOST: str
    DB_PORT: int = Field(default=5432, ge=1, le=65535)
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: SecretStr

    USER_SERVICE_URL: AnyHttpUrl = "https://127.0.0.1:3001"
    IDENTITY_PRODUCT_TOKEN: SecretStr | None = Field(default=None, min_length=43, max_length=128)
    TLS_CA_FILE: str | None = None
    USER_SERVICE_TIMEOUT_SECONDS: float = Field(default=3.0, gt=0, le=10)

    ORDER_READ_TOKEN: SecretStr | None = Field(default=None, min_length=43, max_length=128)
    ORDER_RESERVE_TOKEN: SecretStr | None = Field(default=None, min_length=43, max_length=128)
    ORDER_CONFIRM_TOKEN: SecretStr | None = Field(default=None, min_length=43, max_length=128)
    ORDER_RELEASE_TOKEN: SecretStr | None = Field(default=None, min_length=43, max_length=128)

    @field_validator("USER_SERVICE_URL")
    @classmethod
    def verified_transport(cls, value):
        if value.scheme != "https":
            raise ValueError("Se requiere HTTPS para la autenticación interna")
        return value

    @model_validator(mode="after")
    def check_credentials(self):
        tokens = [secret.get_secret_value() for secret in self.service_credentials.values() if secret is not None]
        if tokens and (len(set(tokens)) != 4 or not all(token.isascii() and token.isalnum() for token in tokens)):
            raise ValueError("Se requieren cuatro credenciales técnicas distintas y alfanuméricas")
        return self

    @property
    def service_credentials(self):
        return {
            "products:order-read": self.ORDER_READ_TOKEN,
            "stock:reserve": self.ORDER_RESERVE_TOKEN,
            "stock:confirm": self.ORDER_CONFIRM_TOKEN,
            "stock:release": self.ORDER_RELEASE_TOKEN,
        }

    @property
    def DATABASE_URL(self) -> URL:
        return URL.create(
            "postgresql+psycopg", username=self.DB_USER, password=self.DB_PASSWORD.get_secret_value(),
            host=self.DB_HOST, port=self.DB_PORT, database=self.DB_NAME,
        )


settings = Settings()
