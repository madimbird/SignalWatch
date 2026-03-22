# SignalWatch

**SignalWatch** is a full-stack **real-time market anomaly detection dashboard**. It ingests streaming (simulated or polled) equity prices, maintains an in-memory rolling window per ticker, applies statistical rules (log-return z-score, rolling return volatility, optional Bollinger bands), and pushes **ticks**, **snapshots**, and **anomaly alerts** to a purpose-built React UI over **WebSockets**.

It is the kind of internal tool a quant desk or risk team might use to flag unusual short-horizon price behavior across a configurable watchlist.

![SignalWatch dashboard](docs/Screenshot.png)

## Why it exists

- Demonstrates a **clean streaming pipeline**: server-driven events, not polling the UI for prices.
- Shows **signal logic** that is testable in isolation from I/O.
- Keeps **operational knobs** (thresholds, window size, data source) in configuration rather than code.

## Architecture

| Layer | Responsibility |
|--------|----------------|
| **FastAPI** (`backend/signalwatch_api/main.py`) | REST (`/api/health`, `/api/watchlist`), WebSocket (`/ws`), CORS, app lifespan. |
| **RollingPriceStore** | Thread-safe deque per symbol; fixed-length history for statistics. |
| **AnomalyDetector** | Pure functions / class: z-score on log returns, `volatility_multiplier × σ_returns`, Bollinger touch. |
| **MarketEngine** | Simulated geometric random walk (with occasional jumps) or Yahoo quote polling via `httpx`; broadcasts JSON envelopes. |
| **ConnectionManager** | Fan-out to WebSockets with per-client error isolation (bad clients do not take down the hub). |
| **React + Vite** | Watchlist, Recharts price panel, animated alert feed; dev proxy to the API. |

### Design decisions

1. **WebSockets over SSE** — Bidirectional channel is reserved for future client commands (e.g. subscribe subsets); heartbeats keep some proxies from closing idle connections.
2. **In-memory store** — Simplest correct model for a single-node demo; horizontal scale would need Redis/Kafka and shared detector input.
3. **Simulated default feed** — Works offline and in CI; `SIGNALWATCH_DATA_SOURCE=yahoo` enables real quotes (unofficial Yahoo endpoint; may rate-limit or change).
4. **Typed envelopes** — Every WS message has a `type` field so the UI and tests stay explicit.
5. **Test route gate** — `POST /__test/tick` exists only when `SIGNALWATCH_ENABLE_TEST_ROUTES=true`, supporting an integration test without leaving a hole in production defaults.

## Prerequisites

- **Python 3.11+**
- **Node.js 20+** (for the frontend; 18 often works)

## Quick start

### 1. Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # optional; defaults work for local dev
uvicorn signalwatch_api.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. Frontend

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/api` and `/ws` to **http://127.0.0.1:8000**.

### Optional: live quotes

Set in `backend/.env`:

```env
SIGNALWATCH_DATA_SOURCE=yahoo
SIGNALWATCH_TICK_INTERVAL_SECONDS=3
```

Restart Uvicorn. If Yahoo blocks or returns empty results, the API logs a warning and sends an `error` frame on the WebSocket.

## Tests

From `backend/`:

```bash
pip install -r requirements.txt
pytest -v
```

- **Unit tests** cover the anomaly detector (edge cases, z-score, Bollinger contribution).
- **Integration test** connects a WebSocket, injects a spiking tick via `POST /__test/tick` (with test settings), and asserts an `anomaly` frame is received.

The integration test uses `SIGNALWATCH_ENABLE_BACKGROUND_FEED=false` so the stream is deterministic.

## Environment variables

See **`backend/.env.example`** for the full list. All backend variables use the prefix **`SIGNALWATCH_`**.

## Project layout

```
signalwatch/
├── backend/
│   ├── signalwatch_api/    # Application package
│   ├── tests/
│   ├── requirements.txt
│   ├── pytest.ini
│   └── .env.example
├── frontend/
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── docs/
├── README.md
└── .gitignore
```

## Push to GitHub

1. Create a new empty repository on [GitHub](https://github.com/new) (no README or `.gitignore`, since this repo already has them). Name it e.g. `signalwatch`.

2. In a terminal from this project folder:

```bash
cd signalwatch
git remote add origin https://github.com/YOUR_USERNAME/signalwatch.git
git push -u origin main
```

Use SSH instead if you prefer: `git@github.com:YOUR_USERNAME/signalwatch.git`.

If you use the [GitHub CLI](https://cli.github.com/) (`gh auth login` first):

```bash
cd signalwatch
gh repo create signalwatch --private --source=. --remote=origin --push
```

## Production notes

- Run Uvicorn behind a reverse proxy with TLS; set `SIGNALWATCH_CORS_ORIGINS` to your deployed UI origin only.
- Do **not** enable `SIGNALWATCH_ENABLE_TEST_ROUTES` in production.
- Tune `SIGNALWATCH_Z_SCORE_THRESHOLD`, `SIGNALWATCH_VOLATILITY_MULTIPLIER`, and window size for your asset class and bar frequency.

## License

MIT (or replace with your preferred license for your portfolio).
"# SignalWatch" 
