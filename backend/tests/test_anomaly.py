"""Unit tests for statistical anomaly detection."""

import math

import pytest

from signalwatch_api.anomaly import AnomalyDetector, _log_returns, _rolling_mean_std
from signalwatch_api.config import Settings


def test_evaluate_insufficient_history_returns_no_alert() -> None:
    """With a single close, we cannot compute returns — no alert."""
    settings = Settings()
    det = AnomalyDetector(settings)
    r = det.evaluate("TEST", [50.0], 50.0)
    assert r.alert is None
    assert r.last_return_z is None


def test_evaluate_quiet_market_no_alert() -> None:
    """Flat prices produce zero log returns and no anomaly."""
    settings = Settings(z_score_threshold=3.0, volatility_multiplier=2.5, use_bollinger=True)
    det = AnomalyDetector(settings)
    closes = [100.0, 100.0, 100.0, 100.0]
    r = det.evaluate("TEST", closes, closes[-1])
    assert r.alert is None


def test_evaluate_large_spike_triggers_z_score() -> None:
    """A sudden jump relative to quiet history should raise an alert."""
    settings = Settings(
        z_score_threshold=1.5,
        volatility_multiplier=10.0,
        use_bollinger=False,
    )
    det = AnomalyDetector(settings)
    base = [100.0 + (i % 4) * 0.03 for i in range(25)]
    spike = base + [130.0]
    r = det.evaluate("TEST", spike, spike[-1])
    assert r.alert is not None
    assert r.last_return_z is not None
    assert abs(r.last_return_z) >= settings.z_score_threshold


def test_evaluate_rejects_mismatched_last_price() -> None:
    """Guard: closes[-1] must match the price under test."""
    settings = Settings()
    det = AnomalyDetector(settings)
    with pytest.raises(ValueError, match="last element"):
        det.evaluate("TEST", [1.0, 2.0], 99.0)


def test_rolling_mean_std_single_value() -> None:
    """One sample has defined mean and zero variance path."""
    mean, std = _rolling_mean_std([42.0])
    assert mean == 42.0
    assert std == 0.0


def test_log_returns_skips_non_positive() -> None:
    """Non-positive prices are omitted from return series."""
    assert _log_returns([0.0, 1.0]) == []
    seq = [10.0, 20.0]
    out = _log_returns(seq)
    assert len(out) == 1
    assert out[0] == pytest.approx(math.log(2.0))


def test_bollinger_touch_contributes() -> None:
    """Price outside bands should appear in alert reasons when enabled."""
    settings = Settings(
        z_score_threshold=99.0,
        volatility_multiplier=99.0,
        use_bollinger=True,
        bollinger_k=2.0,
    )
    det = AnomalyDetector(settings)
    # Wandering then huge jump outside tight band from prior window
    closes = [100.0, 101.0, 100.5, 100.2, 100.1] + [100.0] * 10 + [140.0]
    r = det.evaluate("X", closes, closes[-1])
    assert r.alert is not None
    assert "Bollinger" in r.alert.message
