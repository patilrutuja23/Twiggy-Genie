from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Twiggy Genie API"
    ENV: str = "development"
    DEBUG: bool = False

    # PostgreSQL (Neon) in production; SQLite fallback supported for local dev/tests.
    DATABASE_URL: str = "sqlite:///./twiggy_genie.db"

    # Security / JWT
    JWT_SECRET_KEY: str = "change-me-in-production-super-secret-jwt-key-twiggy-genie-2026"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440  # 24h

    # Groq AI (GROQ_MODEL env var always overrides DEFAULT_GROQ_MODEL)
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = DEFAULT_GROQ_MODEL

    @field_validator("GROQ_MODEL", mode="before")
    @classmethod
    def _normalize_groq_model(cls, v: object) -> str:
        if v is None:
            return DEFAULT_GROQ_MODEL
        cleaned = str(v).strip()
        return cleaned or DEFAULT_GROQ_MODEL

    # Commerce rules
    DELIVERY_FEE_FLAT: int = 35
    TAX_RATE: float = 0.05
    CONFIRMATION_TTL_SECONDS: int = 600  # 10 minutes
    HIGH_VALUE_THRESHOLD: int = 2000

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Dataset path
    DATASET_DIR: str = str(
        Path(__file__).resolve().parents[2] / "dataset" / "twiggy_genie_v1"
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENV.strip().lower() in ("prod", "production")

    @property
    def has_default_jwt_secret(self) -> bool:
        return self.JWT_SECRET_KEY.startswith("change-me-in-production")

    @property
    def normalized_database_url(self) -> str:
        url = self.DATABASE_URL.strip()
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://") and "+psycopg" not in url:
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
