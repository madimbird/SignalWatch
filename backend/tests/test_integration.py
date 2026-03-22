"""End-to-end style tests: HTTP + WebSocket + injected tick → anomaly event."""

from fastapi.testclient import TestClient

from signalwatch_api.config import Settings
from signalwatch_api.main import create_app


def test_ws_receives_anomaly_after_test_tick_injection() -> None:
    """
    Connect WebSocket, inject a spiking tick via test route, read until anomaly.

    Background feed is off so the stream is deterministic for assertions.
    """
    settings = Settings(
        watchlist="AAPL",
        enable_test_routes=True,
        enable_background_feed=False,
        z_score_threshold=1.5,
        rolling_window_size=40,
        use_bollinger=True,
    )
    app = create_app(settings)

    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            first = ws.receive_json()
            assert first["type"] == "snapshot"
            assert "tickers" in first["payload"]

            resp = client.post(
                "/__test/tick",
                json={"symbol": "AAPL", "price": 135.0, "force_anomaly_context": True},
            )
            assert resp.status_code == 200

            saw_tick = False
            saw_anomaly = False
            for _ in range(50):
                msg = ws.receive_json()
                if msg["type"] == "tick":
                    saw_tick = True
                    assert msg["payload"]["symbol"] == "AAPL"
                elif msg["type"] == "anomaly":
                    saw_anomaly = True
                    assert msg["payload"]["symbol"] == "AAPL"
                    break
                elif msg["type"] == "error":
                    raise AssertionError(f"Unexpected error frame: {msg}")

            assert saw_tick, "expected a tick message after injection"
            assert saw_anomaly, "expected anomaly broadcast after spike"


def test_health_and_watchlist() -> None:
    """REST endpoints return JSON without background feed."""
    settings = Settings(
        watchlist="MSFT",
        enable_background_feed=False,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        w = client.get("/api/watchlist")
        assert w.status_code == 200
        body = w.json()
        assert len(body["tickers"]) == 1
        assert body["tickers"][0]["symbol"] == "MSFT"
