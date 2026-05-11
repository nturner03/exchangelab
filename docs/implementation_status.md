# Implementation Status

This page compares the current codebase to the long-term vision in [Realistic Stock Market Simulation Plan](realistic_stock_market_simulation_plan.md).

## Implemented

### WebUI-first vertical slice

- FastAPI backend entrypoint.
- React/Vite WebUI.
- WebUI run creation.
- WebUI lifecycle controls: pause, resume, stop, step, and speed change.
- Run list.
- Live dashboard.
- Saved-run analysis view.
- WebSocket live snapshot stream.
- REST endpoints for lifecycle commands and saved history.

### Simulation core

- Minute-step simulation engine.
- 390-minute trading day.
- Configurable stock count, simulated days, seed, starting regime, speed, event toggle, and start-paused behavior.
- Synthetic stocks with sectors, prices, beta values, drift, volatility, and volume.
- Synthetic market index.
- Sector indices.
- Log-return price compounding.
- Positive price and index guardrails.
- Deterministic seeded behavior.

### Regimes and events

- Regime enum covering normal, boom, recession, crash, recovery, stagflation, and high-volatility states.
- Markov regime transitions at day boundaries.
- Regime drift and volatility multipliers.
- Regime segment persistence.
- Scheduled market events.
- Random market, sector, and stock events.
- Event decay.
- Event effects on return, volatility, and volume.
- Event persistence and filtering endpoint.

### Persistence and analysis

- Local run directories under `data/runs/`.
- SQLite-backed persisted metadata, market history, sector history, stock history, events, regimes, aggregate intervals, replay frames, and summary.
- Full-minute storage through 2,520 trading days and Extreme Long Mode aggregate stock history above that horizon.
- Run deletion from the WebUI and REST API.
- Summary metrics: final index, total return, high, low, total volume, stock count, best symbol, worst symbol, event count, and regime change count.
- Historical range, interval, and limit parameters for market, sector, and stock history endpoints.

### Tests and tools

- Backend tests for seeded repeatability, positive prices, snapshot shape, lifecycle behavior, run completion, event behavior, regime transitions, and SQLite persistence.
- Simulation benchmark script.
- Backend and frontend development scripts.

## Partially Implemented

- Smooth live visualization: live snapshots are lightweight and buffered, but the frontend uses normal React state updates rather than an explicit render scheduler.
- Saved-run analysis: core views exist, but they are basic charts and tables without zoom, pan, overlays, markers, or deep statistical breakdowns.
- Event engine: direct target effects exist, but richer event interpretation and realized-impact analysis are not implemented.
- Regime engine: regime transitions and multipliers exist, but crash correlation spikes, liquidity changes, and sector-specific macro sensitivities are not implemented.
- Historical downsampling: endpoints support stride-based `5m`, `hour`, and `day` intervals, but there is no min/max preserving decimation or server-side aggregation.

## Not Implemented Yet

### Storage and scale

- Parquet time-series storage.
- Compressed or partitioned stock history.
- Format migrations.

### Market realism

- Stochastic volatility.
- Intraday volatility curve.
- Intraday volume curve.
- Overnight gaps.
- Earnings calendar.
- Market breadth metrics.
- Drawdown timeline metrics beyond high/low summary.
- Liquidity approximation.
- Bid/ask spread approximation.
- Correlation spikes during crashes.
- Mean reversion.
- Sector-specific recession, boom, and event sensitivities beyond direct event targets.

### WebUI refinement

- User-selected live watchlists.
- Market breadth panel.
- Volatility panel.
- Volume and liquidity panel beyond current volume metrics.
- Regime background shading.
- Event markers on charts.
- Event detail drilldowns.
- Regime analysis charts.
- Export controls.
- Frontend automated tests.

### Trading and portfolio extension

- Portfolio model.
- Broker simulation.
- Orders and trades.
- Matching engine or order book.
- Transaction costs.
- Slippage.
- Market impact from agents.
- Trading agents.
- Strategy backtesting.
- Reinforcement learning environment wrapper.

### Product and deployment

- Auth, users, teams, or tenant isolation.
- Distributed workers or queues.
- Cloud deployment.
- Real broker integrations.
- Real market data ingestion.
- Production observability.

## Current MVP Assessment

The current repository satisfies the main WebUI-first prototype goal: a local user can start, control, watch, stop or complete, persist, and inspect synthetic market runs through the browser.

The largest remaining gaps are storage scalability, richer saved-run analysis, more realistic market microstructure and correlation behavior, and trading or portfolio extensions.
