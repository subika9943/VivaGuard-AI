from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "VivaGuard AI"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "vivaguard-dev-secret-key-change-in-production-9f8e7d6c5b4a"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Default to local SQLite when DATABASE_URL is not explicitly set so local dev works out of the box.
    # In Docker / Render, DATABASE_URL is configured to PostgreSQL (postgresql+psycopg2://...).
    DATABASE_URL: str = "sqlite:///./vivaguard.db"

    # Server-side AI configuration (never exposed to frontend)
    AI_PROVIDER: str = "rule_based"  # openai | gemini | anthropic | rule_based
    AI_API_KEY: str = ""
    AI_MODEL: str = "gpt-4o-mini"
    AI_BASE_URL: str = ""

    # Computer Vision & Privacy
    CV_ENGINE: str = "auto"  # auto | opencv | mediapipe | demo
    CV_DEMO_MODE_ALLOWED: bool = True
    SAVE_VIDEO_RECORDINGS: bool = False
    VIDEO_RETENTION_HOURS: int = 0

    FRONTEND_PUBLIC_URL: str = "http://localhost:5173"
    PORT: int = 8000

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def normalized_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif url.startswith("postgresql://") and "+psycopg2" not in url and "+asyncpg" not in url:
            url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
