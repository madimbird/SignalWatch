import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TickerSnapshot } from "../types";

interface Props {
  ticker: TickerSnapshot | undefined;
}

/**
 * Rolling close visualization with optional Bollinger reference lines.
 */
export function PriceChart({ ticker }: Props) {
  if (!ticker) {
    return (
      <div className="chart chart--empty">
        <p>Select a symbol from the watchlist.</p>
      </div>
    );
  }

  const data = ticker.recent_closes.map((price, i) => ({
    i,
    price,
  }));

  if (data.length === 0) {
    return (
      <div className="chart chart--empty">
        <p>Waiting for price history for {ticker.symbol}…</p>
      </div>
    );
  }

  const last = ticker.last_price ?? data[data.length - 1].price;
  const ymin = Math.min(...data.map((d) => d.price)) * 0.998;
  const ymax = Math.max(...data.map((d) => d.price)) * 1.002;

  return (
    <div className="chart">
      <div className="chart__header">
        <h2 className="chart__symbol">{ticker.symbol}</h2>
        <div className="chart__meta">
          <span className="chart__last">{last.toFixed(4)}</span>
          {ticker.z_score != null && (
            <span className="chart__z" title="Last return z-score (from server tick)">
              z {ticker.z_score > 0 ? "+" : ""}
              {ticker.z_score.toFixed(2)}
            </span>
          )}
        </div>
      </div>
      <div className="chart__plot">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="fillPrice" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--accent)" stopOpacity={0.35} />
                <stop offset="100%" stopColor="var(--accent)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 6" stroke="var(--grid)" vertical={false} />
            <XAxis dataKey="i" hide />
            <YAxis
              domain={[ymin, ymax]}
              orientation="right"
              tick={{ fill: "var(--muted)", fontSize: 11 }}
              tickFormatter={(v) => Number(v).toFixed(2)}
              width={56}
            />
            <Tooltip
              contentStyle={{
                background: "var(--panel-2)",
                border: "1px solid var(--border)",
                borderRadius: 8,
              }}
              labelStyle={{ color: "var(--muted)" }}
              formatter={(value: number) => [value.toFixed(4), "close"]}
            />
            {ticker.upper_band != null && (
              <ReferenceLine
                y={ticker.upper_band}
                stroke="var(--warn)"
                strokeDasharray="4 4"
                strokeOpacity={0.7}
              />
            )}
            {ticker.lower_band != null && (
              <ReferenceLine
                y={ticker.lower_band}
                stroke="var(--warn)"
                strokeDasharray="4 4"
                strokeOpacity={0.7}
              />
            )}
            <Area
              type="monotone"
              dataKey="price"
              stroke="none"
              fill="url(#fillPrice)"
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="price"
              stroke="var(--accent)"
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
