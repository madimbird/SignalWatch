"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the API, feed, and anomaly engine."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="SIGNALWATCH_",
        extra="ignore",
    )

    host: str = Field(default="0.0.0.0", description="Bind address for Uvicorn.")
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        description="Comma-separated list of allowed CORS origins.",
    )
    watchlist: str = Field(
        default="AAPL,MSFT,GOOGL,AMZN,TSLA",
        description="Comma-separated ticker symbols to track.",
    )
    rolling_window_size: int = Field(
        default=120,
        ge=5,
        description="Number of recent closes kept per ticker for statistics.",
    )
    z_score_threshold: float = Field(
        default=3.0,
        gt=0,
        description="Absolute z-score above which a return is flagged as anomalous.",
    )
    volatility_multiplier: float = Field(
        default=2.5,
        gt=0,
        description="Return magnitude must exceed this times rolling std to flag (secondary rule).",
    )
    bollinger_k: float = Field(
        default=2.0,
        gt=0,
        description="Bollinger band width in standard deviations from the rolling mean.",
    )
    use_bollinger: bool = Field(
        default=True,
        description="If true, price outside Bollinger bands contributes to anomaly signals.",
    )
    tick_interval_seconds: float = Field(
        default=1.0,
        gt=0,
        description="Simulated tick cadence when not using an external quote API.",
    )
    data_source: str = Field(
        default="simulated",
        description="simulated | yahoo — Yahoo uses unofficial chart API (no key).",
    )
    stale_data_seconds: float = Field(
        default=120.0,
        gt=0,
        description="After this many seconds without a tick, ticker is considered stale.",
    )
    max_ws_message_bytes: int = Field(
        default=65_536,
        ge=1024,
        description="Drop outbound WS payloads larger than this to protect clients.",
    )
    enable_test_routes: bool = Field(
        default=False,
        description="Expose POST /__test/tick for integration tests only.",
    )
    enable_background_feed: bool = Field(
        default=True,
        description="Run simulated or Yahoo polling loop; disable in automated tests.",
    )
    log_level: str = Field(default="INFO")

    @field_validator("data_source")
    @classmethod
    def normalize_data_source(cls, v: str) -> str:
        """Normalize data source to lowercase."""
        normalized = v.strip().lower()
        if normalized not in ("simulated", "yahoo"):
            raise ValueError("data_source must be 'simulated' or 'yahoo'")
        return normalized

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins into a list."""
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def watchlist_symbols(self) -> List[str]:
        """Parse watchlist into uppercased symbols."""
        return [s.strip().upper() for s in self.watchlist.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance (singleton per process)."""
    return Settings()


def clear_settings_cache() -> None:
    """Clear settings singleton so tests can reload env."""
    get_settings.cache_clear()
