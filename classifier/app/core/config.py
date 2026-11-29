from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Balance Classifier API"
    secret_key: str = "change-me"
    database_url: str = "postgresql+psycopg://balance:balance@localhost:5432/balance"
    cors_origins: list[str] = ["http://localhost:5173"]
    # LOCAL keeps joblib files in model_data_dir. BLOB keeps them in a private
    # Vercel Blob store and needs the `vercel` extra (specs/classifier-model-storage-blob.md).
    model_storage: Literal["LOCAL", "BLOB"] = "LOCAL"
    model_data_dir: str = "data"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("model_storage", mode="before")
    @classmethod
    def _uppercase_model_storage(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


settings = Settings()
