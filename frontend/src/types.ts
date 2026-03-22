/** Shared shapes for REST and WebSocket payloads from the SignalWatch API. */

export type AnomalySeverity = "low" | "medium" | "high";

export interface TickerSnapshot {
  symbol: string;
  last_price: number | null;
  last_update: string | null;
  is_stale: boolean;
  rolling_mean: number | null;
  rolling_std: number | null;
  upper_band: number | null;
  lower_band: number | null;
  /** Present after at least one tick frame; mirrors server-side return z-score. */
  z_score?: number | null;
  recent_closes: number[];
}

export interface AnomalyAlert {
  id: string;
  symbol: string;
  detected_at: string;
  severity: AnomalySeverity;
  message: string;
  metrics: Record<string, unknown>;
}

export type WsMessage =
  | { type: "snapshot"; payload: { tickers: TickerSnapshot[] } }
  | {
      type: "tick";
      payload: {
        symbol: string;
        price: number;
        timestamp: string;
        rolling_mean: number | null;
        rolling_std: number | null;
        upper_band: number | null;
        lower_band: number | null;
        z_score: number | null;
      };
    }
  | { type: "anomaly"; payload: AnomalyAlert }
  | { type: "error"; payload: { message: string } }
  | { type: "heartbeat"; payload: Record<string, unknown> };
