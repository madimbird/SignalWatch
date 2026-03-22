"""Pydantic models for API and WebSocket payloads."""

from datetime import datetime
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class AnomalySeverity(str, Enum):
    """Coarse severity tier derived from how far signals exceed thresholds."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PricePoint(BaseModel):
    """One timestamped trade or close used inside per-ticker rolling windows."""

    timestamp: datetime
    price: float = Field(gt=0)
    volume: Optional[float] = Field(default=None, ge=0)


class TickerSnapshot(BaseModel):
    """Aggregate state for dashboards: last quote, bands, and a short close trail."""

    symbol: str
    last_price: Optional[float] = None
    last_update: Optional[datetime] = None
    is_stale: bool = False
    rolling_mean: Optional[float] = None
    rolling_std: Optional[float] = None
    upper_band: Optional[float] = None
    lower_band: Optional[float] = None
    recent_closes: List[float] = Field(default_factory=list, max_length=500)


class AnomalyAlert(BaseModel):
    """User-facing anomaly record with human-readable copy and diagnostic metrics."""

    id: str
    symbol: str
    detected_at: datetime
    severity: AnomalySeverity
    message: str
    metrics: dict = Field(default_factory=dict)


class WSEnvelope(BaseModel):
    """Discriminated wrapper so the UI can switch on ``type`` without guessing."""

    type: Literal["snapshot", "tick", "anomaly", "error", "heartbeat"]
    payload: dict


class TestTickRequest(BaseModel):
    """Payload for the gated ``/__test/tick`` route used in automated integration tests."""

    symbol: str
    price: float = Field(gt=0)
    force_anomaly_context: bool = Field(
        default=False,
        description="If true, preceding synthetic history is seeded for a reliable z-score spike.",
    )

    @field_validator("symbol")
    @classmethod
    def upper_symbol(cls, v: str) -> str:
        """Normalize ticker to uppercase."""
        s = v.strip().upper()
        if not s:
            raise ValueError("symbol must be non-empty")
        return s
