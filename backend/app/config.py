"""Settings, read once from the environment (and `.env` at the repository root).

Secrets live only here and in the environment. Nothing in this module logs them.
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class CitySource:
    """One Byte City server we accept events from and call: a Test Runner or the Evaluator."""

    source_id: str
    url: str
    key: str


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://golden:golden@localhost:55432/golden"

    # Primary city source (Test Runner while building). Its id names the runs it produced.
    city_url: str = "http://localhost:12027"
    city_key: str = ""
    city_source_id: str = "primary"

    # Optional second source, set when the Evaluator's URL and key arrive.
    eval_city_url: str = ""
    eval_city_key: str = ""

    # Requests per second we allow ourselves per run; the city's limit is 10.
    city_requests_per_second: float = 8.0
    city_timeout_seconds: float = 10.0

    # Background loops.
    worker_poll_seconds: float = 0.2
    catch_up_every_seconds: float = 10.0
    max_gap_wait_seconds: float = 3.0

    max_event_bytes: int = Field(default=1_000_000)
    # LLM (plan §10). "auto" uses the LLM when a key is set; "off" never calls it.
    groq_api_key: str = ""
    llm_mode: str = "auto"
    llm_model: str = "openai/gpt-oss-20b"
    llm_fallback_model: str = "openai/gpt-oss-120b"
    llm_vision_model: str = "qwen/qwen3.8-27b"
    llm_timeout_seconds: float = 10.0
    llm_primary_timeout_seconds: float = 6.0
    llm_tokens_per_minute: int = 16_000
    llm_requests_per_minute: int = 30

    # Portal cookies are Secure on the server (HTTPS); plain http works locally.
    cookie_secure: bool = False
    log_level: str = "INFO"

    def city_sources(self) -> list[CitySource]:
        sources = []
        if self.city_key:
            sources.append(
                CitySource(self.city_source_id, self.city_url.rstrip("/"), self.city_key)
            )
        if self.eval_city_url and self.eval_city_key:
            sources.append(
                CitySource("evaluator", self.eval_city_url.rstrip("/"), self.eval_city_key)
            )
        return sources

    def source(self, source_id: str) -> CitySource:
        for candidate in self.city_sources():
            if candidate.source_id == source_id:
                return candidate
        raise KeyError(f"No city source named {source_id!r} is configured")


@lru_cache
def get_settings() -> Settings:
    return Settings()
