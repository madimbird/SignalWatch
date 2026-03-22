import { useCallback, useEffect, useRef, useState } from "react";
import type { AnomalyAlert, TickerSnapshot, WsMessage } from "../types";

const MAX_ALERTS = 80;
const RECONNECT_BASE_MS = 1200;
const RECONNECT_MAX_MS = 30_000;

function wsUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws`;
}

/**
 * Hydrates tickers from REST, then maintains live state over WebSocket with backoff reconnect.
 */
export function useSignalWatch() {
  const [tickers, setTickers] = useState<Map<string, TickerSnapshot>>(new Map());
  const [alerts, setAlerts] = useState<AnomalyAlert[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [conn, setConn] = useState<"connecting" | "open" | "closed" | "error">(
    "connecting",
  );
  const [lastError, setLastError] = useState<string | null>(null);
  const attemptRef = useRef(0);
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<number | null>(null);

  const applyMessage = useCallback((msg: WsMessage) => {
    if (msg.type === "snapshot") {
      const m = new Map<string, TickerSnapshot>();
      for (const t of msg.payload.tickers) {
        m.set(t.symbol, t);
      }
      setTickers(m);
      setSelected((prev) => {
        if (prev && m.has(prev)) return prev;
        const first = msg.payload.tickers[0]?.symbol ?? null;
        return first;
      });
      return;
    }
    if (msg.type === "tick") {
      const p = msg.payload;
      setTickers((prev) => {
        const next = new Map(prev);
        const cur = next.get(p.symbol);
        const closes = cur?.recent_closes ? [...cur.recent_closes] : [];
        closes.push(p.price);
        const trimmed = closes.slice(-120);
        next.set(p.symbol, {
          symbol: p.symbol,
          last_price: p.price,
          last_update: p.timestamp,
          is_stale: false,
          rolling_mean: p.rolling_mean,
          rolling_std: p.rolling_std,
          upper_band: p.upper_band,
          lower_band: p.lower_band,
          z_score: p.z_score,
          recent_closes: trimmed,
        });
        return next;
      });
      return;
    }
    if (msg.type === "anomaly") {
      setAlerts((a) => [msg.payload, ...a].slice(0, MAX_ALERTS));
      return;
    }
    if (msg.type === "error") {
      setLastError(msg.payload.message);
      return;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    const clearTimer = () => {
      if (timerRef.current != null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };

    const connect = () => {
      if (cancelled) return;
      setConn("connecting");
      const url = wsUrl();
      let socket: WebSocket;
      try {
        socket = new WebSocket(url);
      } catch (e) {
        setConn("error");
        setLastError(e instanceof Error ? e.message : "WebSocket construct failed");
        scheduleReconnect();
        return;
      }
      wsRef.current = socket;

      socket.onopen = () => {
        if (cancelled) return;
        attemptRef.current = 0;
        setConn("open");
        setLastError(null);
      };

      socket.onmessage = (ev) => {
        if (cancelled) return;
        try {
          const data = JSON.parse(String(ev.data)) as WsMessage;
          applyMessage(data);
        } catch {
          setLastError("Malformed message from server");
        }
      };

      socket.onerror = () => {
        if (!cancelled) setLastError("WebSocket connection error");
      };

      socket.onclose = () => {
        wsRef.current = null;
        if (cancelled) return;
        setConn("closed");
        scheduleReconnect();
      };
    };

    const scheduleReconnect = () => {
      if (cancelled) return;
      clearTimer();
      attemptRef.current += 1;
      const exp = Math.min(
        RECONNECT_MAX_MS,
        RECONNECT_BASE_MS * 2 ** Math.min(attemptRef.current, 8),
      );
      const jitter = exp * 0.2 * Math.random();
      timerRef.current = window.setTimeout(connect, exp + jitter);
    };

    void (async () => {
      try {
        const r = await fetch("/api/watchlist");
        if (!r.ok) {
          throw new Error(`watchlist HTTP ${r.status}`);
        }
        const body = (await r.json()) as { tickers: TickerSnapshot[] };
        const m = new Map<string, TickerSnapshot>();
        for (const t of body.tickers) m.set(t.symbol, t);
        if (!cancelled) {
          setTickers(m);
          setSelected((prev) => {
            if (prev && m.has(prev)) return prev;
            return body.tickers[0]?.symbol ?? null;
          });
        }
      } catch (e) {
        if (!cancelled) {
          setLastError(e instanceof Error ? e.message : "Failed to load watchlist");
        }
      }
      connect();
    })();

    return () => {
      cancelled = true;
      clearTimer();
      wsRef.current?.close();
      wsRef.current = null;
    };
  }, [applyMessage]);

  return {
    tickers,
    alerts,
    selected,
    setSelected,
    conn,
    lastError,
    clearError: () => setLastError(null),
  };
}
