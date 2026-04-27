# Realistic Stock Market Simulation — High-Level Project Plan

This is the broad simulation vision for ExchangeLab. For implementation, start with:

1. [Implementation Handoff](implementation_handoff.md)
2. [WebUI-First Requirements](webui_first_requirements.md)
3. [Personal Prototype Scope](personal_prototype_scope.md)

Those documents define the MVP and should take priority when this file describes a larger or more ambitious future system.

## 1. Project Overview

Build a Python-based stock market simulation that generates realistic synthetic minute-level stock prices across stocks, sectors, market regimes, and event conditions. The simulation should model individual stocks, sector-wide behavior, market-wide movements, recessions, booms, crashes, news events, volatility shifts, and correlated asset behavior.

The initial scope is a personal-scale prototype for experimentation on one machine. The architecture should leave room for future portfolio simulation, trading agents, reinforcement learning agents, order flow, slippage, liquidity, and strategy evaluation, but those should not drive the MVP implementation.

The WebUI is the main entry point for the project. A user should start, pause, resume, step, stop, inspect live simulations, and revisit saved past simulations through the browser. CLI scripts are useful for development and tests, but they should not become the primary product workflow. The WebUI should show smooth, responsive graphs that update continuously without appearing choppy, even when the underlying simulation is stepping very quickly.

---

## 2. Primary Goals

### Core Simulation Goals

- Simulate a synthetic stock market at minute-level granularity.
- Update every stock once per simulated trading minute.
- Support multiple stocks across multiple sectors.
- Model market-wide behavior, sector behavior, and stock-specific behavior.
- Include realistic volatility, correlation, drift, jumps, and regime changes.
- Include news and macroeconomic events that affect stocks, sectors, or the entire market.
- Support recessions, booms, crashes, recoveries, and normal market periods.
- Store all simulation history for saved-run analysis.
- Save completed and stopped runs so they can be inspected later.
- Keep the system modular enough to later add portfolios, trading agents, order books, and reinforcement learning environments.

### WebUI Goals

- Be the primary control surface for simulation lifecycle actions.
- Start, pause, resume, step, stop, and change speed for simulation runs.
- Provide a live spectator interface for running simulations.
- Show smooth, continuously updating charts during simulation.
- Allow users to inspect the market as a whole, sectors, and individual stocks.
- Provide saved-run analysis views after a run completes or is stopped.
- Support fast simulation speeds without overwhelming the frontend.
- Use efficient data streaming, aggregation, throttling, and buffering.
- Make the simulation visually understandable, not just numerically accurate.

---

## 3. Project Name

Use the repository/project name: **ExchangeLab**.

Older candidate names should not be used for package names, app titles, or generated code unless the project is explicitly renamed later.

---

## 4. High-Level Architecture

The eventual project can be split into several major subsystems. The MVP should implement only the pieces required for the WebUI-first vertical slice.

```text
exchangelab/
│
├── backend/
│   ├── main.py
│   ├── config.py
│   │
│   ├── simulation/
│   │   ├── engine.py
│   │   ├── clock.py
│   │   ├── market.py
│   │   ├── stock.py
│   │   ├── sector.py
│   │   ├── regime.py
│   │   ├── factors.py
│   │   └── history.py
│   │
│   ├── events/
│   │   ├── event.py
│   │   ├── event_engine.py
│   │   ├── event_templates.py
│   │   └── event_calendar.py
│   │
│   ├── analytics/
│   │   ├── metrics.py
│   │   ├── aggregation.py
│   │   ├── returns.py
│   │   ├── volatility.py
│   │   └── drawdowns.py
│   │
│   ├── api/
│   │   ├── routes.py
│   │   ├── websocket.py
│   │   ├── schemas.py
│   │   └── snapshots.py
│   │
│   ├── storage/
│   │   ├── run_store.py
│   │   ├── parquet_store.py
│   │   └── sqlite_store.py
│   │
│   └── trading/                 # future extension, not MVP
│       ├── portfolio.py
│       ├── order.py
│       ├── broker.py
│       └── agent.py
│
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── pages/
│   │   ├── components/
│   │   ├── charts/
│   │   ├── hooks/
│   │   ├── api/
│   │   └── state/
│   │
│   └── package.json
│
├── notebooks/
│   └── experiments.ipynb
│
├── tests/
│
├── README.md
└── pyproject.toml
```

The backend should be Python. The frontend can be a modern WebUI using React, TypeScript, and a charting library suitable for fast live updates. For the first prototype, keep everything local: one backend process, one frontend dev server, and local run storage.

---

## 5. Recommended Technology Stack

### Backend

Use Python for all simulation logic.

Recommended libraries:

```text
numpy          numerical simulation
pandas         tabular analysis and run exports
polars         optional high-performance tabular processing
scipy          probability distributions and calibration
pydantic       config and schema validation
fastapi        backend API
uvicorn        ASGI server
websockets     live simulation streaming
pyarrow        Parquet storage
sqlite         lightweight run metadata storage
numba          optional simulation acceleration
```

### Frontend

Recommended stack:

```text
React
TypeScript
Vite
Zustand or Redux Toolkit
Apache ECharts, Plotly, uPlot, or Lightweight Charts
WebSocket client
TailwindCSS or CSS modules
```

For very smooth real-time charts, strongly consider:

```text
uPlot
TradingView Lightweight Charts
Apache ECharts with careful throttling
```

Plotly is useful for rich exploratory saved-run analysis, but may be less ideal for very high-frequency live chart updates if many series are being updated at once.

---

## 6. Simulation Design

### 6.1 Simulation Clock

The simulation should operate on simulated trading minutes.

Assume a standard U.S. trading day:

```text
9:30 AM to 4:00 PM
390 minutes per trading day
252 trading days per simulated year
```

The simulation should support different execution speeds:

```text
1x realtime
10x speed
100x speed
maximum speed
paused
step manually
```

The simulation clock should be independent from wall-clock time. This allows the simulation to run faster than real time while still producing minute-level simulated data.

### 6.2 Market Model

The market should include a synthetic index representing broad market performance.

The market index should be driven by:

- Long-term drift
- Market volatility
- Current regime
- Macro events
- Random shocks
- Correlated sector movement

Example market regimes:

```text
Normal
Boom
Recession
Crash
Recovery
Stagflation
High-volatility sideways market
```

The regime system should affect:

- Market drift
- Market volatility
- Correlation between stocks
- Event frequency
- Probability of negative jumps
- Sector dispersion
- Liquidity conditions

### 6.3 Regime Engine

Use a Markov regime-switching model.

Each simulated day or week, the market has some probability of transitioning between regimes.

Example transitions:

```text
Normal -> Boom
Normal -> Recession
Normal -> Crash
Boom -> Normal
Boom -> Crash
Recession -> Recovery
Crash -> Recovery
Recovery -> Normal
```

The system should store regime history so the WebUI can display when and why market behavior changed.

### 6.4 Sector Model

Each stock belongs to a sector.

Possible sectors:

```text
Technology
Healthcare
Finance
Energy
Consumer Discretionary
Consumer Staples
Industrials
Utilities
Real Estate
Materials
Communication Services
```

Each sector should have its own:

- Base volatility
- Market beta
- Event sensitivity
- Drift bias
- Liquidity profile
- Recession sensitivity
- Boom sensitivity

Sector returns should be correlated with the market, but also contain sector-specific behavior.

### 6.5 Stock Model

Each stock should have a profile containing:

```text
Symbol
Company name
Sector
Starting price
Market beta
Sector beta
Base volatility
Liquidity score
Average volume
Fundamental quality score
Growth score
Dividend score
Debt risk score
News sensitivity
Earnings volatility
```

Each minute, the stock should update based on:

```text
market return
sector return
stock-specific random movement
current volatility
active events
liquidity effects
jump events
mean-reversion effects, if enabled
```

A reasonable first return model:

```text
stock_return =
    market_beta * market_return
  + sector_beta * sector_return
  + stock_drift
  + volatility * idiosyncratic_noise
  + event_impact
  + liquidity_noise
```

Use log returns internally so prices remain positive and compound naturally.

### 6.6 Volatility Model

Volatility should not be constant.

Support:

- Baseline volatility
- Regime-adjusted volatility
- Event-driven volatility spikes
- Mean-reverting volatility
- Intraday volatility pattern

Real markets often have higher volatility near market open and market close. The simulation should include an intraday volatility curve.

Example:

```text
High volatility near open
Lower volatility midday
Rising volatility near close
```

### 6.7 Volume Model

Each stock should generate simulated minute-level volume.

Volume should depend on:

- Stock liquidity
- Time of day
- Volatility
- Events
- Market regime
- Sector attention

Volume should also follow an intraday pattern:

```text
High volume near open
Lower volume midday
High volume near close
```

Volume should spike during news events, earnings, crashes, and large price moves.

### 6.8 Event Engine

The event engine should generate and manage events.

Event types:

```text
Market-wide events
Sector-wide events
Stock-specific events
Scheduled events
Random events
Persistent macro events
```

Examples:

```text
Interest rate hike
Inflation surprise
Unemployment report
Banking crisis
Oil supply shock
Semiconductor shortage
AI boom
Regulatory action
Earnings beat
Earnings miss
CEO resignation
Lawsuit
Product launch
Acquisition rumor
Analyst upgrade
Analyst downgrade
Dividend cut
Accounting scandal
```

Each event should define:

```text
Name
Description
Target type
Target symbol, sector, or market
Sentiment
Magnitude
Volatility impact
Volume impact
Duration
Decay rate
Probability
```

Event impacts should decay over time rather than instantly disappearing.

### 6.9 Event Interpretation

Events should not affect all stocks equally.

For example:

```text
An interest rate hike may hurt growth technology stocks more than utilities.
An oil supply shock may help oil producers but hurt airlines.
An AI infrastructure boom may help semiconductor stocks more than consumer staples.
A recession may hurt consumer discretionary stocks more than consumer staples.
```

This should be represented using sector sensitivities and stock-specific sensitivities.

### 6.10 Correlation System

Stocks should be correlated, especially during crashes.

The simulation should support:

- Market factor correlation
- Sector factor correlation
- Stock-specific idiosyncratic noise
- Regime-dependent correlation

During crashes, correlations should increase. This is important for realism because many assets fall together during market stress.

---

## 7. Simulation Engine Runtime Design

### 7.1 Simulation Loop

The engine should run a loop like this:

```text
initialize run
for each simulated day:
    open market
    apply overnight events
    for each simulated minute:
        update market regime if needed
        generate market return
        generate sector returns
        generate events
        update every stock
        update aggregates
        store history
        publish snapshot to WebUI stream
    close market
    store daily summary
finalize run
```

### 7.2 Live Snapshot Generation

The simulation should not stream every internal detail to the frontend at every single step. That will become too expensive.

Instead, generate lightweight live snapshots.

A live snapshot could include:

```text
current simulated timestamp
market index value
market minute return
market daily return
current regime
sector index values
sector returns
largest gainers
largest losers
most volatile stocks
highest volume stocks
recent events
selected stock details
```

The full minute-level history should be stored backend-side and loaded later for saved-run analysis.

### 7.3 Decoupled Simulation and UI Streaming

The simulation engine and WebUI streaming layer should be decoupled.

Do not make the simulation wait for the frontend to render.

Recommended pattern:

```text
Simulation Engine -> Snapshot Buffer -> WebSocket Publisher -> Frontend
```

The simulation can run as fast as possible while the WebSocket publisher sends updates at a controlled display rate.

Example:

```text
Simulation steps: potentially thousands per second
Frontend updates: 10 to 30 times per second
Chart rendering: requestAnimationFrame-based
```

This prevents the UI from becoming choppy or overwhelmed.

---

## 8. WebUI Design

The WebUI is not optional in the MVP. It is the main product surface and should be implemented early enough that backend and simulation choices are validated through real browser workflows.

## 8.1 Main WebUI Modes

The WebUI should have three primary areas:

```text
Run List and Creation
Live Simulation Mode
Saved-Run Analysis Mode
```

### Run List and Creation

Used before or between simulation runs.

Goals:

- Show recent runs and their status.
- Create a new run from default or edited settings.
- Open a running or paused run for live spectating.
- Open a stopped, completed, or failed run for saved-run analysis.
- Delete local runs when no longer needed.

### Live Simulation Mode

Used while the simulation is running.

Goals:

- Control the run without using the terminal.
- Pause, resume, stop, step one simulated minute, and change speed.
- Spectate the market in motion.
- See broad market performance.
- Observe sectors moving differently.
- Watch important events appear.
- Identify major winners and losers.
- Keep charts smooth and readable.

### Saved-Run Analysis Mode

Used after the simulation completes or is stopped. This mode is for saved past runs and should not overlap with live simulation spectating.

Goals:

- Inspect the entire simulation timeline.
- Zoom into specific time windows.
- Compare sectors and stocks.
- Analyze volatility, drawdowns, returns, and event impacts.
- Review major events and market regime changes.
- Export data if needed.

Saved-run analysis should load persisted history through REST or file-backed APIs. It should not depend on live WebSocket snapshots, active simulation tasks, or in-memory chart buffers from the live dashboard.

---

## 8.2 Live Dashboard Layout

The live dashboard should include the following sections.

### Top Status Bar

Display:

```text
Simulation status: running / paused / complete
Current simulated date and time
Current trading day
Current minute of day
Simulation speed
Current market regime
Total market return
Number of active events
```

Controls:

```text
Pause
Resume
Stop
Step while paused
Speed selector
Open saved-run analysis when terminal
```

### Main Market Graph

A single primary graph should show the performance of the whole market.

This can be a synthetic market index normalized to 100 at the start of the simulation.

Features:

```text
Smooth line chart
Live updating
Optional candlestick mode
Regime background shading
Event markers
Drawdown overlay toggle
```

This is the most important chart in the WebUI.

### Sector Performance Graph

Show each sector as a normalized index.

Features:

```text
Multi-line sector chart
Sector return ranking
Sector heatmap
Option to hide/show sectors
```

### Individual Stock Watchlist Graph

Allow the user to select several stocks and compare them.

Features:

```text
Multi-line normalized stock chart
Price view
Return view
Volume overlay
Event markers affecting selected stocks
```

### Market Breadth Panel

Show how broad the move is.

Useful graphs:

```text
Advancers vs decliners
Percentage of stocks above starting price
Percentage of stocks positive on the day
Equal-weight index vs market-cap-weighted index
New highs vs new lows
```

### Volatility Panel

Show market stress.

Useful graphs:

```text
Market volatility over time
Average sector volatility
Top volatile stocks
Regime-adjusted volatility
Event-driven volatility spikes
```

### Volume and Liquidity Panel

Show trading activity.

Useful graphs:

```text
Total simulated market volume
Sector volume breakdown
Highest-volume stocks
Volume spikes by event
Average bid/ask spread approximation, if modeled
```

### Winners and Losers Panel

Tables or compact charts:

```text
Top gainers
Top losers
Most volatile stocks
Highest volume stocks
Biggest event impacts
```

### Event Feed

A live scrolling event feed.

Display:

```text
Timestamp
Event name
Target
Sentiment
Magnitude
Expected duration
Affected stocks/sectors
```

The event feed should allow clicking an event to inspect its modeled impact.

### Regime Timeline

Display current and historical market regimes.

During live mode, this can be a compact horizontal timeline with colored segments.

---

## 8.3 Saved-Run Analysis Views

After a simulation finishes, the WebUI should allow deeper inspection.

### Run Summary View

Display:

```text
Starting market value
Ending market value
Total return
Annualized return
Maximum drawdown
Average volatility
Worst day
Best day
Number of events
Number of regime changes
Best sector
Worst sector
Best stock
Worst stock
```

### Full Market Timeline

A detailed chart of the synthetic market index.

Features:

```text
Zoom and pan
Regime shading
Event markers
Drawdown overlay
Volatility overlay
Volume overlay
```

### Sector Breakdown View

For each sector:

```text
Total return
Volatility
Max drawdown
Best stock
Worst stock
Event sensitivity
Correlation to market
```

Charts:

```text
Sector normalized performance
Sector heatmap
Sector volatility timeline
Sector drawdown chart
```

### Stock Detail View

For a selected stock:

```text
Price history
Returns
Volume
Volatility
Drawdown
Event exposure
Sector comparison
Market comparison
```

Charts:

```text
Candlestick chart
Minute return histogram
Rolling volatility
Volume over time
Event impact timeline
Correlation to market over time
```

### Event Analysis View

Analyze how events affected the simulation.

Features:

```text
List of all events
Filter by market / sector / stock
Filter by positive / negative
Sort by magnitude
Sort by realized impact
Click event to see affected assets
Before/after price impact chart
Decay curve visualization
```

### Regime Analysis View

Show how market behavior changed under different regimes.

Charts:

```text
Return distribution by regime
Volatility by regime
Correlation by regime
Sector performance by regime
Event frequency by regime
Drawdowns by regime
```

---

## 9. Smooth Live Visualization Requirements

The live visualization layer is critical. The simulation may advance much faster than the UI can render, so the UI must be designed around controlled rendering.

### 9.1 Do Not Render Every Simulation Step

If the simulation runs hundreds or thousands of simulated minutes per second, the frontend should not receive or render every minute individually in real time.

Instead:

```text
The backend stores every simulated minute.
The backend sends downsampled or aggregated live snapshots.
The frontend renders at a stable visual update rate.
```

Good target update rates:

```text
10 updates per second for normal live charts
30 updates per second for very smooth charts
60 FPS rendering only if chart library and data volume allow it
```

### 9.2 Use a Snapshot Buffer

Backend flow:

```text
Simulation produces minute states rapidly.
A buffer stores latest state and recent history.
A WebSocket publisher emits snapshots at fixed intervals.
The frontend receives only the latest useful visual state.
```

If the UI falls behind, it should skip old snapshots rather than rendering stale data.

### 9.3 Frontend Rendering Strategy

The frontend should:

```text
Use requestAnimationFrame for visual updates.
Buffer incoming WebSocket messages.
Only render the latest available snapshot per frame.
Avoid expensive full chart re-renders.
Append data points incrementally when possible.
Downsample old data.
Limit the number of live visible points.
```

For example, a live chart could show only the latest N points:

```text
Latest 390 minutes
Latest 5 trading days
Latest 30 simulated days, downsampled
```

The full data remains available after the run completes.

### 9.4 Chart Data Decimation

For long simulations, charts should not attempt to render every point.

Use adaptive decimation:

```text
Show all points for short windows.
Aggregate by 5-minute buckets for medium windows.
Aggregate by hour or day for long windows.
Use min/max preservation for volatile periods.
```

The goal is visual smoothness without hiding important spikes or crashes.

### 9.5 Separate Live Data from Historical Data

Use two different data paths:

```text
Live snapshots: lightweight, streamed over WebSocket.
Historical data: persisted backend-side, fetched through REST for saved-run analysis.
```

This prevents the live stream from becoming too heavy.

Live snapshots and saved-run history are separate data paths. The live stream exists for current spectating only; saved runs must be inspectable later without replaying or reconnecting to the live stream.

### 9.6 Recommended Live Payload Shape

Example WebSocket payload:

```json
{
  "type": "market_snapshot",
  "run_id": "abc123",
  "sim_time": "2035-01-04T10:45:00",
  "minute_index": 75,
  "day_index": 3,
  "regime": "normal",
  "market": {
    "index": 102.4,
    "return_day": 0.006,
    "return_total": 0.024,
    "volatility": 0.18,
    "volume": 125000000
  },
  "sectors": [
    {
      "name": "Technology",
      "index": 104.8,
      "return_day": 0.011,
      "volatility": 0.24,
      "volume": 34000000
    }
  ],
  "top_gainers": [
    {
      "symbol": "SYN1",
      "price": 84.12,
      "return_day": 0.042
    }
  ],
  "top_losers": [
    {
      "symbol": "SYN2",
      "price": 21.53,
      "return_day": -0.031
    }
  ],
  "recent_events": [
    {
      "name": "Inflation Surprise",
      "target_type": "market",
      "sentiment": "negative",
      "magnitude": 0.018
    }
  ]
}
```

---

## 10. Backend API Design

The backend API should be designed around WebUI workflows. REST endpoints handle commands and historical reads. WebSockets handle live snapshots and status notifications.

### REST Endpoints

Suggested endpoints:

```text
POST   /api/runs
POST   /api/runs/{run_id}/pause
POST   /api/runs/{run_id}/resume
POST   /api/runs/{run_id}/stop
POST   /api/runs/{run_id}/step
PATCH  /api/runs/{run_id}/speed
GET    /api/runs
GET    /api/runs/{run_id}
GET    /api/runs/{run_id}/summary
GET    /api/runs/{run_id}/market-history
GET    /api/runs/{run_id}/sector-history
GET    /api/runs/{run_id}/stocks/{symbol}/history
GET    /api/runs/{run_id}/events
GET    /api/runs/{run_id}/regimes
GET    /api/runs/{run_id}/metrics
```

Use `POST /api/runs` as the main WebUI create-and-start action. A script-based `start` command can exist for development, but it should call the same backend path or service layer.

### WebSocket Endpoints

```text
WS /ws/runs/{run_id}/live
```

Stream:

```text
market snapshots
event notifications
run status updates
simulation speed changes
completion notification
```

---

## 11. Data Storage

For the personal prototype, keep storage local and simple. SQLite plus Parquet is a good target, but JSONL files behind a `RunStore` interface are acceptable for the first vertical slice if they reduce setup friction. Do not design distributed storage, retention services, or migration-heavy infrastructure for the MVP.

### Run Metadata

Use SQLite for run metadata:

```text
run_id
start_time
end_time
simulation_config
number_of_days
number_of_stocks
status
summary metrics
```

### Time-Series Data

Use Parquet for efficient time-series storage.

Suggested files:

```text
runs/{run_id}/market.parquet
runs/{run_id}/sectors.parquet
runs/{run_id}/stocks.parquet
runs/{run_id}/events.parquet
runs/{run_id}/regimes.parquet
runs/{run_id}/summary.json
```

For large runs, partition stock history:

```text
runs/{run_id}/stocks/symbol=AAPL_SYN/part.parquet
runs/{run_id}/stocks/symbol=MSFT_SYN/part.parquet
```

This makes saved-run inspection faster.

---

## 12. Configuration System

The simulation should be configurable.

Example configuration:

```yaml
simulation:
  days: 252
  minutes_per_day: 390
  speed: max
  random_seed: 42

market:
  starting_index: 100.0
  initial_regime: normal
  enable_regime_switching: true
  enable_macro_events: true

stocks:
  count: 100
  starting_price_min: 10
  starting_price_max: 500
  generate_synthetic_profiles: true

visualization:
  websocket_updates_per_second: 20
  max_live_points: 2000
  enable_downsampling: true
```

Using config files makes it easier to run different experiments.

---

## 13. Future Portfolio and Trading Extension

The initial project should not require simulated traders. However, the design should leave clear hooks for them.

Future modules:

```text
Portfolio
Broker
Order
Trade
Execution engine
Trading agent
Market maker
Order book
Transaction costs
Slippage
Price impact
```

Future trading agents:

```text
Buy-and-hold investor
Momentum trader
Mean-reversion trader
News trader
Sector rotation trader
Risk-parity allocator
Reinforcement learning trader
Genetic algorithm strategy optimizer
```

The market simulation should expose a clean state interface:

```python
market_state = simulation.get_state()
orders = agent.decide(market_state)
simulation.apply_orders(orders)
```

At first, prices can be exogenous. Later, portfolio agents can influence prices through order flow and liquidity.

---

## 14. Testing Strategy

### Simulation Correctness Tests

Test that:

```text
Prices never become negative.
All stocks update once per simulated minute.
Market index updates correctly.
Sector indices update correctly.
Events decay correctly.
Regime transitions follow valid states.
History length matches expected number of simulated minutes.
```

### Statistical Behavior Tests

Test that:

```text
Higher volatility stocks have wider return distributions.
High-beta stocks respond more strongly to market moves.
Sector events affect the correct sectors.
Market crashes increase correlation.
Recession regimes produce worse average returns than boom regimes.
Event-driven jumps are visible in price history.
```

### WebUI Performance Tests

Test that:

```text
Live charts remain smooth at high simulation speed.
Frontend does not try to render every backend step.
WebSocket payloads remain small.
Old snapshots are skipped if the frontend falls behind.
Saved-run charts can load persisted histories without freezing.
```

---

## 15. Development Roadmap

## Phase 1 — WebUI-First Vertical Slice

Build:

```text
FastAPI backend skeleton
Run manager
React WebUI shell
Run list page
Create-run form
Live run page with lifecycle controls
Simulation clock
Stock class
Sector class
Market class
Basic GBM-style price updates
Step-based minute update loop
In-memory latest snapshot
Local run history storage
WebSocket snapshot stream
```

Goal:

```text
A user can create, pause, resume, step, stop, and watch a small simulation from the WebUI.
```

---

## Phase 2 — Saved-Run Inspection

Add:

```text
Saved-run summary page
Market history endpoint
Sector history endpoint
Stock history endpoint
Event and regime endpoints
Saved run reload
Basic charts for saved completed and stopped runs
```

Goal:

```text
The WebUI can inspect saved results after a run completes or is stopped, without relying on live spectating state.
```

---

## Phase 3 — Correlated Market and Sector Model

Add:

```text
Market factor
Sector factors
Stock beta
Sector beta
Synthetic market index
Sector indices
Correlation-aware returns
```

Goal:

```text
Stocks should move together in realistic ways while still having individual variation.
```

---

## Phase 4 — Regimes and Events

Add:

```text
Market regimes
Markov regime switching
Market-wide events
Sector events
Stock-specific events
Event decay
Volatility and volume effects from events
```

Goal:

```text
The market should experience booms, recessions, crashes, recoveries, and news shocks.
```

---

## Phase 5 — Live WebUI Refinement

Improve:

```text
Main market graph
Sector performance graph
Stock watchlist graph
Event feed
Top gainers and losers
Regime indicator
Market breadth and volume panels
```

Emphasize:

```text
Smooth live graph updates
Buffered WebSocket messages
Controlled frontend render rate
Incremental chart updates
Skipping stale snapshots when needed
```

Goal:

```text
A user should be able to spectate the market while the simulation is running quickly.
```

---

## Phase 6 — Saved-Run Analysis Refinement

Improve:

```text
Run summary page
Full market timeline
Sector analysis page
Stock detail page
Event analysis page
Regime analysis page
Export controls
```

Goal:

```text
After the simulation finishes, the user should be able to inspect what happened in detail.
```

---

## Phase 7 — Realism Enhancements

Add:

```text
Stochastic volatility
Intraday volatility curve
Intraday volume curve
Overnight gaps
Earnings calendar
Market breadth metrics
Drawdown metrics
Liquidity approximation
Bid/ask spread approximation
Correlation spikes during crashes
```

Goal:

```text
The simulation should start to feel like a realistic synthetic financial market rather than a simple random walk.
```

---

## Phase 8 — Trading and Portfolio Extension

Add:

```text
Portfolio class
Order system
Broker simulation
Transaction costs
Slippage
Trading agents
Strategy backtesting
Optional RL environment wrapper
```

Goal:

```text
Use the synthetic market as an environment for testing trading strategies and portfolio behavior.
```

---

## 16. Minimum Viable Product

The MVP should include:

```text
Python simulation engine
25 to 100 synthetic stocks
5 sectors
Minute-level updates
Market index
Sector indices
Basic market regimes
Basic events
FastAPI backend
Run lifecycle API
WebSocket live snapshots
React WebUI
Run list and create-run form
Live run controls: pause, resume, stop, step, speed
Live market graph
Live sector graph
Top gainers/losers
Event feed
Saved-run summary page
Saved run history
```

The MVP should prove that the market can be controlled from the WebUI, streamed smoothly, visualized live, stopped or completed, saved locally, and inspected later through a separate saved-run analysis path.

---

## 17. Key Design Principles

### Keep Simulation and Visualization Decoupled

The simulation should not depend on frontend rendering speed.

### Store Full Data, Stream Small Data

The backend should store all minute-level history for saved-run analysis, but only stream lightweight snapshots live.

### Use Log Returns Internally

This makes price modeling cleaner and avoids negative prices.

### Make Realism Layered

Do not try to build every realism feature at once. Add realism in layers:

```text
basic returns
correlation
regimes
events
volatility
volume
liquidity
trading agents
```

### Prioritize Smooth WebUI Updates

The WebUI should feel fluid. Choppy charts will make the simulation feel worse even if the backend model is sophisticated.

Use:

```text
WebSocket buffering
fixed visual update rate
requestAnimationFrame
incremental chart updates
downsampling
snapshot skipping
frontend state minimization
```

---

## 18. Long-Term Vision

The long-term version of this project can become a complete synthetic financial market laboratory.

Possible future capabilities:

```text
Train reinforcement learning trading agents
Simulate retail trader behavior
Simulate institutional trading
Model order books
Create synthetic economic histories
Stress-test portfolios
Compare trading strategies across regimes
Generate artificial market crises
Simulate market bubbles
Study emergent market behavior
Build a game-like stock market sandbox
```

The final system should be useful both as a technical simulation project and as an experimental environment for algorithmic trading, portfolio management, and agent-based financial behavior.
