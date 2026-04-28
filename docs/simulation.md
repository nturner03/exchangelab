# Simulation

## Clock

The simulation advances in one-minute steps using a fixed trading day:

- Start time: `2035-01-02 09:30`.
- Minutes per trading day: `390`.
- Simulated day index: `minute_index // 390`.

Calendar weekends and holidays are not modeled.

## Run Configuration

`RunConfig` supports:

- `name`: display name.
- `seed`: deterministic random seed.
- `stock_count`: 5 to 200 synthetic stocks.
- `simulated_days`: 1 to 252 trading days.
- `starting_regime`: one of the implemented regime names.
- `speed`: `1x`, `10x`, `100x`, or `max`.
- `events_enabled`: enables scheduled and random event generation.
- `start_paused`: creates the run in paused state.

## Market Universe

The engine generates synthetic stocks named `SYN001`, `SYN002`, and so on. Stocks are assigned round-robin across these sectors:

```text
Technology
Healthcare
Financials
Industrials
Consumer
Energy
Utilities
```

Each stock has generated starting price, market beta, sector beta, annual drift, annual volatility, and baseline volume.

## Return Model

The engine uses log-return compounding and clamps prices and indices above zero.

Each minute:

- The market index updates from base drift, regime drift and volatility multipliers, Gaussian noise, and active market event impact.
- Sector indices update from market return, sector-specific noise, and active sector event impact.
- Stock prices update from stock drift, market beta, sector beta, idiosyncratic noise, and active stock event impact.
- Volume is generated from baseline volume, return activity, random activity, and active event volume multipliers.

The model is deterministic for a given seed and configuration.

## Regimes

Implemented regimes:

```text
normal
boom
recession
crash
recovery
stagflation
high_volatility
```

`RegimeEngine` applies drift and volatility multipliers from `REGIME_PARAMS`. At each day boundary after day zero, it may transition through a Markov transition table. Regime segments are stored with start minute, optional end minute, drift multiplier, volatility multiplier, and reason.

The current regime system affects market drift and volatility. It does not yet model correlation spikes, liquidity conditions, or detailed sector-specific recession and boom sensitivities.

## Events

`EventCalendar` can generate:

- Scheduled market events at minute 30 every fifth simulated day.
- Random market, sector, and stock events with probabilities adjusted by current regime.
- Placeholder events used by tests.

Events include kind, target type, target, start minute, duration, magnitude, decay, sentiment, volatility impact, volume impact, affected targets, template ID, and source.

Active events decay over their duration and can affect:

- Market returns, volatility, and volume.
- Target sector returns, volatility, and volume.
- Target stock returns, volatility, and volume.

The event system is deterministic for a given seed. It is template-based and does not yet include a scheduled earnings calendar, event analysis UI, realized-impact attribution, or cross-sector interpretation rules beyond direct target effects.

## Snapshots

Each step produces an `EngineStep` with:

- A lightweight `MarketSnapshot`.
- One market row.
- Sector rows.
- Stock rows.
- Newly generated events.
- Regime changes.

Snapshots include top gainers, top losers, and a fixed watchlist based on the first generated stocks. Full stock history is persisted separately and is not included in live snapshot payloads.
