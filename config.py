"""Central, typed application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_mode: str = "mock"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    embedding_provider: str = "local"
    openai_embedding_model: str = "text-embedding-3-small"
    demo_username: str = "demo_ops_user"
    database_path: Path = BASE_DIR / "data" / "fx_demo.db"
    rag_docs_path: Path = BASE_DIR / "rag_docs"
    faiss_path: Path = BASE_DIR / "data" / "faiss"
    rag_top_k: int = Field(default=4, ge=1, le=10)
    max_investigation_rounds: int = Field(default=3, ge=1, le=3)
    rate_tolerance_pips: dict[str, float] = {
        "EUR/USD": 2.0,
        "GBP/USD": 2.0,
        "USD/JPY": 2.0,
        "AUD/USD": 2.0,
        "USD/SGD": 2.0,
    }

    @property
    def use_live_agents(self) -> bool:
        return self.app_mode.lower() == "live" and bool(self.openai_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    if not settings.database_path.is_absolute():
        settings.database_path = BASE_DIR / settings.database_path
    return settings
