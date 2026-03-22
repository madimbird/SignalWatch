import type { TickerSnapshot } from "../types";

interface Props {
  tickers: TickerSnapshot[];
  selected: string | null;
  onSelect: (symbol: string) => void;
}

/**
 * Left rail: selectable symbols with last price and staleness.
 */
export function Watchlist({ tickers, selected, onSelect }: Props) {
  return (
    <aside className="watchlist" aria-label="Watchlist">
      <header className="watchlist__head">
        <span className="watchlist__title">Watchlist</span>
        <span className="watchlist__count">{tickers.length}</span>
      </header>
      <ul className="watchlist__list">
        {tickers.map((t) => {
          const isSel = t.symbol === selected;
          return (
            <li key={t.symbol}>
              <button
                type="button"
                className={`watchlist__row ${isSel ? "watchlist__row--active" : ""} ${
                  t.is_stale ? "watchlist__row--stale" : ""
                }`}
                onClick={() => onSelect(t.symbol)}
              >
                <span className="watchlist__sym">{t.symbol}</span>
                <span className="watchlist__px">
                  {t.last_price != null ? t.last_price.toFixed(2) : "—"}
                </span>
                {t.is_stale && <span className="watchlist__badge">STALE</span>}
              </button>
            </li>
          );
        })}
      </ul>
    </aside>
  );
}
