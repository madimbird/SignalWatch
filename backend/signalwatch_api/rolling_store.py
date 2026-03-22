"""In-memory rolling price history per ticker."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Deque, Dict, List, Optional

from signalwatch_api.schemas import PricePoint


def _utc_now() -> datetime:
    """Return timezone-aware UTC now for consistent serialization."""
    return datetime.now(timezone.utc)


@dataclass
class TickerWindow:
    """
    Thread-safe deque of recent prices with fixed maxlen.

    Used as the canonical per-symbol buffer before any network fan-out.
    """

    symbol: str
    maxlen: int
    _closes: Deque[float] = field(init=False)
    _times: Deque[datetime] = field(init=False)
    _lock: Lock = field(default_factory=Lock, repr=False)

    def __post_init__(self) -> None:
        if self.maxlen < 2:
            raise ValueError("maxlen must be at least 2 for return-based stats")
        self._closes = deque(maxlen=self.maxlen)
        self._times = deque(maxlen=self.maxlen)

    def append(self, price: float, at: Optional[datetime] = None) -> None:
        """Record a new close; drops oldest when full."""
        if price <= 0:
            raise ValueError("price must be positive")
        ts = at if at is not None else _utc_now()
        with self._lock:
            self._closes.append(price)
            self._times.append(ts)

    def last(self) -> Optional[PricePoint]:
        """Most recent point, or None if empty."""
        with self._lock:
            if not self._closes:
                return None
            return PricePoint(
                timestamp=self._times[-1],
                price=self._closes[-1],
            )

    def closes_list(self) -> List[float]:
        """Copy of closes oldest-to-newest."""
        with self._lock:
            return list(self._closes)

    def clear(self) -> None:
        """Remove all observations (e.g. test isolation)."""
        with self._lock:
            self._closes.clear()
            self._times.clear()


class RollingPriceStore:
    """
    Registry of :class:`TickerWindow` instances keyed by uppercased symbol.

    Unknown symbols raise ``KeyError`` so typos fail loudly instead of silently
    growing unbounded memory.
    """

    def __init__(self, symbols: List[str], window_size: int) -> None:
        if not symbols:
            raise ValueError("symbols must be non-empty")
        self._windows: Dict[str, TickerWindow] = {
            s.upper(): TickerWindow(symbol=s.upper(), maxlen=window_size)
            for s in symbols
        }
        self._lock = Lock()

    def symbols(self) -> List[str]:
        """All tracked symbols."""
        with self._lock:
            return sorted(self._windows.keys())

    def record(self, symbol: str, price: float, at: Optional[datetime] = None) -> None:
        """Append a price for symbol; raises KeyError if unknown symbol."""
        key = symbol.upper()
        with self._lock:
            if key not in self._windows:
                raise KeyError(f"Unknown symbol: {symbol}")
        self._windows[key].append(price, at)

    def window_for(self, symbol: str) -> TickerWindow:
        """Return the window for symbol."""
        key = symbol.upper()
        with self._lock:
            if key not in self._windows:
                raise KeyError(f"Unknown symbol: {symbol}")
            return self._windows[key]

    def seed_history(self, symbol: str, prices: List[float]) -> None:
        """Replace synthetic history for tests (oldest first)."""
        w = self.window_for(symbol)
        w.clear()
        base = _utc_now()
        for i, p in enumerate(prices):
            w.append(p, at=base + timedelta(seconds=i))
