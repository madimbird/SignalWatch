import { AlertFeed } from "./components/AlertFeed";
import { PriceChart } from "./components/PriceChart";
import { Watchlist } from "./components/Watchlist";
import { useSignalWatch } from "./hooks/useSignalWatch";

export default function App() {
  const { tickers, alerts, selected, setSelected, conn, lastError, clearError } =
    useSignalWatch();

  const list = [...tickers.values()].sort((a, b) => a.symbol.localeCompare(b.symbol));
  const active = selected ? tickers.get(selected) : undefined;

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__brand">
          <span className="topbar__logo" aria-hidden />
          <div>
            <h1 className="topbar__name">SignalWatch</h1>
            <p className="topbar__tag">Streaming anomaly desk</p>
          </div>
        </div>
        <div className="topbar__status">
          <span
            className={`status-dot status-dot--${conn}`}
            title={conn === "open" ? "Connected" : conn}
          />
          <span className="status-label">
            {conn === "open"
              ? "Live"
              : conn === "connecting"
                ? "Connecting…"
                : "Reconnecting…"}
          </span>
        </div>
      </header>

      {lastError && (
        <div className="banner banner--error" role="alert">
          <span>{lastError}</span>
          <button type="button" className="banner__dismiss" onClick={clearError}>
            Dismiss
          </button>
        </div>
      )}

      <main className="layout">
        <Watchlist tickers={list} selected={selected} onSelect={setSelected} />
        <PriceChart ticker={active} />
        <AlertFeed alerts={alerts} />
      </main>
    </div>
  );
}
