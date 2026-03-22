"""Market data simulation and optional Yahoo quote polling."""

from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from signalwatch_api.anomaly import AnomalyDetector
from signalwatch_api.config import Settings
from signalwatch_api.connections import ConnectionManager
from signalwatch_api.rolling_store import RollingPriceStore
from signalwatch_api.schemas import AnomalyAlert, TickerSnapshot, WSEnvelope

logger = logging.getLogger(__name__)

# Starting prices for simulation — only used when no history exists yet.
_DEFAULT_SEEDS: Dict[str, float] = {
    "AAPL": 185.0,
    "MSFT": 380.0,
    "GOOGL": 140.0,
    "AMZN": 175.0,
    "TSLA": 245.0,
}


class MarketEngine:
    """
    Orchestrates ticks: update rolling store, run anomaly detection, broadcast.

    The engine is process-local; scaling out would require a shared bus (Redis, etc.).
    """

    def __init__(
        self,
        settings: Settings,
        store: RollingPriceStore,
        detector: AnomalyDetector,
        connections: ConnectionManager,
    ) -> None:
        self._settings = settings
        self._store = store
        self._detector = detector
        self._connections = connections
        self._last_sim_price: Dict[str, float] = {}
        self._http_client: Optional[httpx.AsyncClient] = None
        self._shutdown = asyncio.Event()

    def mark_shutdown(self) -> None:
        """Signal background loops to exit."""
        self._shutdown.set()

    async def _ensure_http(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            timeout = httpx.Timeout(10.0, connect=5.0)
            self._http_client = httpx.AsyncClient(timeout=timeout, follow_redirects=True)
        return self._http_client

    async def aclose(self) -> None:
        """Close HTTP resources."""
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    async def broadcast_snapshot(self) -> None:
        """Push full watchlist state to all WebSocket clients."""
        snapshots = self.build_snapshots()
        env = WSEnvelope(
            type="snapshot",
            payload={"tickers": [s.model_dump(mode="json") for s in snapshots]},
        )
        await self._connections.broadcast_json(env.model_dump(mode="json"))

    def build_snapshots(self) -> List[TickerSnapshot]:
        """Build REST/WS snapshots with staleness derived from last tick time."""
        now = datetime.now(timezone.utc)
        stale_after = self._settings.stale_data_seconds
        out_snaps: List[TickerSnapshot] = []
        for sym in self._store.symbols():
            w = self._store.window_for(sym)
            closes = w.closes_list()
            last_pt = w.last()
            last_price = last_pt.price if last_pt else None
            last_update = last_pt.timestamp if last_pt else None
            is_stale = True
            if last_update is not None:
                age = (now - last_update).total_seconds()
                is_stale = age > stale_after

            mean = std = upper = lower = None
            if len(closes) >= 2:
                res = self._detector.evaluate(sym, closes, closes[-1], at=last_update)
                mean, std = res.rolling_mean, res.rolling_std
                upper, lower = res.upper_band, res.lower_band

            out_snaps.append(
                TickerSnapshot(
                    symbol=sym,
                    last_price=last_price,
                    last_update=last_update,
                    is_stale=is_stale,
                    rolling_mean=mean,
                    rolling_std=std,
                    upper_band=upper,
                    lower_band=lower,
                    recent_closes=closes[-60:] if len(closes) > 60 else closes,
                )
            )
        return out_snaps

    async def process_tick(
        self,
        symbol: str,
        price: float,
        at: Optional[datetime] = None,
    ) -> None:
        """
        Record one price, evaluate anomalies, broadcast tick and optional alert.

        Raises ValueError for invalid inputs; callers should catch and log.
        """
        if price <= 0:
            raise ValueError("price must be positive")
        sym = symbol.upper()
        self._store.record(sym, price, at=at)
        w = self._store.window_for(sym)
        closes = w.closes_list()
        ts = at or (w.last().timestamp if w.last() else datetime.now(timezone.utc))
        result = self._detector.evaluate(sym, closes, closes[-1], at=ts)

        tick_env = WSEnvelope(
            type="tick",
            payload={
                "symbol": sym,
                "price": price,
                "timestamp": ts.isoformat(),
                "rolling_mean": result.rolling_mean,
                "rolling_std": result.rolling_std,
                "upper_band": result.upper_band,
                "lower_band": result.lower_band,
                "z_score": result.last_return_z,
            },
        )
        await self._connections.broadcast_json(tick_env.model_dump(mode="json"))

        if result.alert is not None:
            await self._emit_anomaly(result.alert)

    async def _emit_anomaly(self, alert: AnomalyAlert) -> None:
        env = WSEnvelope(
            type="anomaly",
            payload=alert.model_dump(mode="json"),
        )
        await self._connections.broadcast_json(env.model_dump(mode="json"))

    def _next_simulated_price(self, symbol: str) -> float:
        """Geometric random walk with rare jump to exercise anomaly paths in demos."""
        prev = self._last_sim_price.get(symbol)
        if prev is None:
            base = _DEFAULT_SEEDS.get(symbol, 100.0)
            prev = base * random.uniform(0.98, 1.02)
        # Occasional shock helps the dashboard show alerts without manual injection.
        if random.random() < 0.02:
            shock = random.choice([-1.0, 1.0]) * random.uniform(0.04, 0.12)
        else:
            shock = random.gauss(0, 0.002)
        nxt = max(0.01, prev * (1.0 + shock))
        self._last_sim_price[symbol] = nxt
        return nxt

    async def run_simulated_loop(self) -> None:
        """Periodic synthetic ticks for all symbols until shutdown."""
        interval = self._settings.tick_interval_seconds
        while not self._shutdown.is_set():
            try:
                for sym in self._store.symbols():
                    price = self._next_simulated_price(sym)
                    await self.process_tick(sym, price)
            except Exception as exc:  # noqa: BLE001 — keep feed alive
                logger.exception("Simulated tick failed: %s", exc)
                err = WSEnvelope(
                    type="error",
                    payload={"message": "Simulated feed error; retrying next interval."},
                )
                await self._connections.broadcast_json(err.model_dump(mode="json"))
            try:
                await asyncio.wait_for(self._shutdown.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue

    async def run_yahoo_loop(self) -> None:
        """Poll Yahoo quote endpoint for each symbol on an interval."""
        interval = max(self._settings.tick_interval_seconds, 2.0)
        client = await self._ensure_http()
        url = "https://query1.finance.yahoo.com/v7/finance/quote"
        while not self._shutdown.is_set():
            symbols = self._store.symbols()
            params = {"symbols": ",".join(symbols)}
            headers = {
                "User-Agent": "SignalWatch/1.0 (research dashboard)",
                "Accept": "application/json",
            }
            try:
                resp = await client.get(url, params=params, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                quotes = data.get("quoteResponse", {}).get("result") or []
                by_sym = {q.get("symbol", "").upper(): q for q in quotes}
                for sym in symbols:
                    q = by_sym.get(sym)
                    if not q:
                        logger.warning("Yahoo quote missing for %s", sym)
                        continue
                    raw = q.get("regularMarketPrice") or q.get("postMarketPrice")
                    if raw is None:
                        logger.warning("Yahoo returned no price for %s", sym)
                        continue
                    price = float(raw)
                    await self.process_tick(sym, price)
            except httpx.HTTPStatusError as exc:
                logger.error("Yahoo HTTP error: %s", exc)
                err = WSEnvelope(
                    type="error",
                    payload={"message": f"Quote API HTTP error: {exc.response.status_code}"},
                )
                await self._connections.broadcast_json(err.model_dump(mode="json"))
            except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
                logger.error("Yahoo fetch failed: %s", exc)
                err = WSEnvelope(
                    type="error",
                    payload={"message": "Quote API request failed; check network or symbols."},
                )
                await self._connections.broadcast_json(err.model_dump(mode="json"))
            try:
                await asyncio.wait_for(self._shutdown.wait(), timeout=interval)
            except asyncio.TimeoutError:
                continue
