"""Statistical anomaly detection on streaming prices."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from signalwatch_api.config import Settings
from signalwatch_api.schemas import AnomalyAlert, AnomalySeverity


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class DetectionResult:
    """
    Outcome of evaluating one new price against history.

    ``alert`` is set when any configured rule (z-score, return volatility, Bollinger)
    fires; band and return statistics are exposed for UI and logging.
    """

    alert: Optional[AnomalyAlert]
    rolling_mean: Optional[float]
    rolling_std: Optional[float]
    upper_band: Optional[float]
    lower_band: Optional[float]
    last_return_z: Optional[float]


class AnomalyDetector:
    """
    Streaming anomaly rules over the latest close vs rolling history.

    Combines return z-score, a simple return-volatility gate, and optional
    Bollinger-style price envelopes; thresholds come from :class:`Settings`.
    """

    def __init__(self, settings: Settings) -> None:
        self._z_threshold = settings.z_score_threshold
        self._vol_mult = settings.volatility_multiplier
        self._boll_k = settings.bollinger_k
        self._use_boll = settings.use_bollinger

    def evaluate(
        self,
        symbol: str,
        closes: List[float],
        new_price: float,
        at: Optional[datetime] = None,
    ) -> DetectionResult:
        """
        Given full close history including new_price as the latest value,
        compute rolling stats on prior closes and test the latest return.

        ``closes`` must be non-empty and end with ``new_price``.
        """
        if not closes:
            raise ValueError("closes must be non-empty")
        if closes[-1] != new_price:
            raise ValueError("last element of closes must equal new_price")
        if len(closes) < 2:
            return DetectionResult(
                alert=None,
                rolling_mean=None,
                rolling_std=None,
                upper_band=None,
                lower_band=None,
                last_return_z=None,
            )

        prior = closes[:-1]
        prev_price = prior[-1]
        if prev_price <= 0 or new_price <= 0:
            return DetectionResult(
                alert=None,
                rolling_mean=None,
                rolling_std=None,
                upper_band=None,
                lower_band=None,
                last_return_z=None,
            )

        log_ret = math.log(new_price / prev_price)

        mean, std = _rolling_mean_std(prior)
        upper = lower = None
        if mean is not None and std is not None and std > 0:
            upper = mean + self._boll_k * std
            lower = mean - self._boll_k * std

        z: Optional[float] = None
        ret_std: Optional[float] = None
        if len(prior) >= 2:
            rets = _log_returns(prior)
            if rets:
                r_mean = sum(rets) / len(rets)
                r_var = sum((r - r_mean) ** 2 for r in rets) / max(len(rets) - 1, 1)
                ret_std = math.sqrt(r_var) if r_var > 0 else 0.0
                if ret_std and ret_std > 0:
                    z = (log_ret - r_mean) / ret_std

        reasons: List[str] = []
        severity_score = 0

        if z is not None and abs(z) >= self._z_threshold:
            reasons.append(f"return z-score {z:.2f} (threshold ±{self._z_threshold})")
            severity_score = max(severity_score, _z_to_severity_score(z, self._z_threshold))

        if ret_std is not None and ret_std > 0 and abs(log_ret) >= self._vol_mult * ret_std:
            reasons.append(
                f"|log return| {abs(log_ret):.4f} ≥ {self._vol_mult}× rolling return σ ({ret_std:.4f})"
            )
            severity_score = max(severity_score, 2)

        boll_touch = False
        if self._use_boll and upper is not None and lower is not None:
            if new_price > upper or new_price < lower:
                boll_touch = True
                reasons.append(
                    f"price outside Bollinger bands [{lower:.2f}, {upper:.2f}]"
                )
                severity_score = max(severity_score, 1)

        alert: Optional[AnomalyAlert] = None
        if reasons:
            sev = AnomalySeverity.LOW
            if severity_score >= 4:
                sev = AnomalySeverity.HIGH
            elif severity_score >= 2:
                sev = AnomalySeverity.MEDIUM
            alert = AnomalyAlert(
                id=str(uuid.uuid4()),
                symbol=symbol,
                detected_at=at or _utc_now(),
                severity=sev,
                message="; ".join(reasons),
                metrics={
                    "z_score": z,
                    "log_return": log_ret,
                    "rolling_mean_price": mean,
                    "rolling_std_price": std,
                    "rolling_std_return": ret_std,
                    "bollinger_touch": boll_touch,
                },
            )

        return DetectionResult(
            alert=alert,
            rolling_mean=mean,
            rolling_std=std,
            upper_band=upper,
            lower_band=lower,
            last_return_z=z,
        )


def _rolling_mean_std(closes: List[float]) -> Tuple[Optional[float], Optional[float]]:
    """Simple mean and sample std of close prices."""
    if not closes:
        return None, None
    n = len(closes)
    mean = sum(closes) / n
    if n < 2:
        return mean, 0.0
    var = sum((c - mean) ** 2 for c in closes) / (n - 1)
    std = math.sqrt(var) if var > 0 else 0.0
    return mean, std


def _log_returns(closes: List[float]) -> List[float]:
    """Pairwise log returns; skips non-positive prices."""
    out: List[float] = []
    for i in range(1, len(closes)):
        a, b = closes[i - 1], closes[i]
        if a > 0 and b > 0:
            out.append(math.log(b / a))
    return out


def _z_to_severity_score(z: float, threshold: float) -> int:
    """Map |z| beyond threshold to a coarse severity score."""
    excess = abs(z) - threshold
    if excess >= 2.0:
        return 4
    if excess >= 1.0:
        return 3
    return 2
