from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class PostgresSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="POSTGRES_", env_file=".env", extra="ignore"
    )

    db: str = "booking"
    user: str = "booking"
    password: SecretStr = SecretStr("booking")
    host: str = "127.0.0.1"
    port: int = 55432

    @property
    def url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.user,
            password=self.password.get_secret_value(),
            database=self.db,
            host=self.host,
            port=self.port,
        )
