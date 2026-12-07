"""Application settings, loaded from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Infrastructure
    database_url: str = "postgresql+asyncpg://localhost:5432/docintel"
    test_database_url: str = "postgresql+asyncpg://localhost:5432/docintel_test"
    redis_url: str = "redis://localhost:6379/0"
    storage_dir: Path = BACKEND_DIR / "storage"

    # Security
    api_key: str = "dev-local-key"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # AI extraction
    llm_provider: Literal["anthropic", "openai", "heuristic"] = "anthropic"
    llm_model: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None  # OpenAI-compatible gateway, e.g. https://opencode.ai/inference/openai/v1
    llm_timeout_s: float = 90.0
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    llm_fallbacks: bool = True  # Anthropic server-side refusal fallback
    llm_concurrency: int = 4  # parallel extraction calls per document
    embedding_backend: Literal["fastembed", "hash"] = "fastembed"

    # Processing limits
    max_upload_mb: float = 200
    max_request_mb: float = 1000  # whole upload request; refused before the body is read
    max_files_per_request: int = 50
    max_pdf_pages: int = 2000
    ocr_min_chars: int = 30
    ocr_dpi: int = 300
    ocr_workers: int | None = None
    low_confidence: float = 0.7
    stale_processing_s: int = 3660  # worker job_timeout (3600 s) + margin: older 'processing' rows are lost


@lru_cache
def get_settings() -> Settings:
    return Settings()
