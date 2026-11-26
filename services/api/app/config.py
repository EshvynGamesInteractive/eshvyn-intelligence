from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), env_prefix="ESHVYN_", extra="ignore")

    env: str = "development"
    # SQLite for native Mac development; Postgres/Timescale in docker-compose.
    database_url: str = f"sqlite:///{ROOT / 'data' / 'eshvyn.db'}"
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str = "dev-only-change-me"
    access_token_minutes: int = 60 * 24 * 7
    cors_origins: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    cookie_secure: bool = False
    # Collector defaults (kept small for a Mac mini; widen in .env)
    collect_countries: List[str] = ["us", "pk"]
    collect_requests_per_second: float = 1.0
    # In-process daily scheduler (native Mac). Disable in docker (Celery beat handles it).
    scheduler_enabled: bool = True
    schedule_hour: int = 9
    schedule_minute: int = 15
    schedule_countries: List[str] = ["us", "pk"]
    user_agent: str = "EshvynIntelligence/0.1 (market research collector)"
    # AI providers (optional)
    anthropic_api_key: str = ""
    # Licensed estimates (optional). Appfigures Personal Access Token: https://appfigures.com/developers/keys
    appfigures_token: str = ""
    openai_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
