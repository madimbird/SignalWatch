"""FastAPI application entry: REST, WebSocket, and background market feed."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from signalwatch_api.anomaly import AnomalyDetector
from signalwatch_api.config import Settings, clear_settings_cache, get_settings
from signalwatch_api.connections import ConnectionManager
from signalwatch_api.feed import MarketEngine
from signalwatch_api.rolling_store import RollingPriceStore
from signalwatch_api.schemas import TestTickRequest, WSEnvelope

logger = logging.getLogger(__name__)


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    """
    Build the FastAPI app with injected settings (used by tests).

    When ``settings`` is omitted, reads from environment via ``get_settings()``.
    """
    if settings is None:
        settings = get_settings()

    store = RollingPriceStore(
        symbols=settings.watchlist_symbols,
        window_size=settings.rolling_window_size,
    )
    detector = AnomalyDetector(settings)
    connections = ConnectionManager(settings)
    engine = MarketEngine(settings, store, detector, connections)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Start background feed; cancel cleanly on shutdown."""
        app.state.engine = engine
        app.state.settings = settings
        task: Optional[asyncio.Task[None]] = None
        if settings.enable_background_feed:
            if settings.data_source == "yahoo":
                task = asyncio.create_task(engine.run_yahoo_loop(), name="yahoo-feed")
            else:
                task = asyncio.create_task(engine.run_simulated_loop(), name="sim-feed")
        await engine.broadcast_snapshot()
        try:
            yield
        finally:
            engine.mark_shutdown()
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            await engine.aclose()

    app = FastAPI(
        title="SignalWatch API",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    async def health() -> dict:
        """Liveness probe for orchestrators."""
        return {"status": "ok", "source": settings.data_source}

    @app.get("/api/watchlist")
    async def watchlist() -> dict:
        """Current ticker snapshots for initial UI hydration."""
        return {"tickers": [t.model_dump(mode="json") for t in engine.build_snapshots()]}

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket) -> None:
        """
        Real-time stream: snapshot on connect, then ticks, anomalies, errors.

        Clients that disconnect mid-send are dropped without failing the hub.
        """
        await connections.connect(websocket)
        try:
            snap = WSEnvelope(
                type="snapshot",
                payload={
                    "tickers": [t.model_dump(mode="json") for t in engine.build_snapshots()],
                },
            )
            await websocket.send_json(snap.model_dump(mode="json"))
            while True:
                try:
                    await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                except asyncio.TimeoutError:
                    hb = WSEnvelope(type="heartbeat", payload={})
                    await websocket.send_json(hb.model_dump(mode="json"))
                except WebSocketDisconnect:
                    break
        except Exception as exc:  # noqa: BLE001 — close connection with context
            logger.debug("WebSocket handler ended: %s", exc)
        finally:
            await connections.disconnect(websocket)

    if settings.enable_test_routes:

        @app.post("/__test/tick")
        async def test_tick(body: TestTickRequest) -> dict:
            """
            Inject a price tick for integration tests.

            Disabled in production unless SIGNALWATCH_ENABLE_TEST_ROUTES=true.
            """
            if body.force_anomaly_context:
                n = min(30, max(3, settings.rolling_window_size - 1))
                # Tiny drift so return σ > 0; a later spike then produces a finite z-score.
                base_prices = [100.0 + (i % 4) * 0.03 for i in range(n)]
                store.seed_history(body.symbol, base_prices)
            await engine.process_tick(body.symbol, body.price)
            return {"ok": True, "symbol": body.symbol, "price": body.price}

    return app


# Default app for uvicorn signalwatch_api.main:app
app = create_app()


def get_app() -> FastAPI:
    """Uvicorn factory target that respects fresh env in workers."""
    clear_settings_cache()
    return create_app()
