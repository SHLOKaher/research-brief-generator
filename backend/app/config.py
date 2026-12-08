from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Application configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    search_provider: Literal["tavily", "serper", "demo"] = "tavily"
    tavily_api_key: str = ""
    serper_api_key: str = ""

    demo_mode: bool = False
    database_path: str = str(BACKEND_DIR / "research_brief.db")
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    max_agent_iterations: int = 10
    max_compose_retries: int = 3
    fetch_timeout_seconds: float = 12.0
    max_page_bytes: int = 2_000_000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_demo_mode(self) -> bool:
        if self.demo_mode or self.search_provider == "demo":
            return True
        if not self.gemini_api_key or self.gemini_api_key == "your_gemini_api_key_here":
            return True
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()
