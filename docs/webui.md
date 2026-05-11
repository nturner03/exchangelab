# WebUI

## Stack

The frontend is a React and TypeScript app built with Vite. It uses:

- Recharts for line charts.
- `lucide-react` for icons.
- Hash-based local navigation.
- Vite proxying for `/api` and `/ws`.

## Navigation

The app has three views:

```text
#/
#live/{run_id}
#analysis/{run_id}
```

`App.tsx` parses and writes the hash; no routing library is used.

## Runs Page

`RunsPage` provides:

- Run list loaded from `GET /api/runs`.
- Create-run form.
- Inputs for name, seed, stock count, days, starting regime, speed, events enabled, and start paused.
- Storage-mode preview and confirmation for Extreme Long Mode runs.
- Navigation to live view for active runs.
- Navigation to analysis view for all runs.
- Run deletion with a confirmation click.

The page does not currently provide duplicate-run creation, saved presets, or validation messaging beyond backend errors.

## Live Run Page

`LiveRunPage` provides:

- Back and saved-history navigation.
- Run controls for resume, pause, step, stop, and speed changes.
- Progress indicator based on `minute_index / total_minutes`.
- Live metrics for simulated time, minute progress, regime, index, volatility, and volume.
- Market index chart.
- Sector index chart for the first five sectors.
- Watchlist table.
- Top gainers and losers.
- Recent event feed.

The page opens `WS /ws/runs/{run_id}/live` and keeps bounded in-memory chart buffers. It refreshes run metadata through REST when the live stream closes or reaches a terminal status.

## Analysis Page

`RunAnalysisPage` loads persisted data through REST and shows:

- Run metadata and summary metrics.
- Full market timeline.
- Sector comparison chart.
- Stock selector and selected stock price chart.
- Event table.
- Regime timeline.
- Storage capabilities, interval selection, and a persisted replay panel.

The analysis view is separate from live streaming. It does not depend on WebSocket replay or live chart buffers.

## Current UI Limitations

- No frontend test suite is present.
- Charts use simple line rendering without zoom, pan, markers, overlays, or candlesticks.
- Live chart updates are buffered in React state; there is no explicit `requestAnimationFrame` scheduler.
- Watchlist selection is fixed in live mode.
- Analysis history requests use fixed default limits.
- Event and regime analysis are table/list based, not interactive analytical views.
- There is no run deletion workflow.
