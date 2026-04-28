# Events And Regimes Handoff

Last assessed: 2026-04-28

## Purpose

This handoff summarizes the current Events and Regimes state against the docs-as-spec implementation guide, then outlines what still needs to be built.

The relevant docs are:

- `docs/implementation.md`
- `docs/webui_first_requirements.md`
- `docs/personal_prototype_scope.md`
- `docs/realistic_stock_market_simulation_plan.md`

The current code already has the WebUI, API, storage, and model surfaces needed to expose Events and Regimes. The simulation behavior behind those surfaces is still mostly skeletal.

## Current State

### Models And Config

- `RunConfig` supports `starting_regime` and `events_enabled`.
- `RegimeName` includes the documented regime names: `normal`, `boom`, `recession`, `crash`, `recovery`, `stagflation`, and `high_volatility`.
- `SimulationEvent` exists with `id`, `kind`, `target_type`, `target`, `start_minute`, `duration_minutes`, `magnitude`, `decay`, and `description`.
- `RegimeSegment` exists with `name`, `start_minute`, `end_minute`, `drift_multiplier`, and `volatility_multiplier`.
- Frontend TypeScript mirrors the backend event and regime shapes.

Files:

- `backend/exchangelab/simulation/models.py`
- `frontend/src/api/types.ts`

### Regimes

- The engine initializes one regime segment from `RunConfig.starting_regime`.
- `REGIME_PARAMS` applies drift and volatility multipliers to the market, sector, and stock return math.
- The current regime is included in live snapshots.
- `RunStore.create_run()` writes the initial regime segment to `regimes.jsonl`.
- `GET /api/runs/{run_id}/regimes` returns persisted regime rows.
- The analysis page renders a simple regime timeline.

What is missing:

- No regime switching exists.
- No Markov transition model exists.
- Regime segments never close with `end_minute`.
- `regimes.jsonl` only records the initial segment.
- No transition reason or trigger is stored.
- Regimes do not affect event frequency, jump probabilities, correlation, dispersion, or liquidity conditions.
- Summary metrics do not include number of regime changes or regime-specific analytics.

Files:

- `backend/exchangelab/simulation/engine.py`
- `backend/exchangelab/runs/store.py`
- `backend/exchangelab/api/routes.py`
- `frontend/src/pages/RunAnalysisPage.tsx`

### Events

- `EventCalendar` exists, but its docstring states that generation and effects are intentionally deferred.
- `events_starting_at()` can return preexisting events for the current minute.
- `active_impact()` always returns `0.0`.
- `add_placeholder()` can manually add an event, but no production code calls it.
- The engine already calls `active_impact()` for market, sector, and stock returns.
- The engine stores `starting_events` in `events.jsonl` through `RunStore.append_step()`.
- The live snapshot includes `recent_events`.
- `GET /api/runs/{run_id}/events` returns persisted event rows.
- The live page and analysis page render simple event panels.

What is missing:

- No event generation exists.
- No scheduled, random, market-wide, sector-wide, stock-specific, or persistent macro events exist.
- No event templates exist.
- No sentiment, volatility impact, volume impact, probability, affected asset list, realized impact, or event category metadata exists.
- No event decay is applied, even though the model has a `decay` field.
- No event-driven return, volatility, or volume effects are applied.
- No sector sensitivity or stock-specific sensitivity model exists.
- The live WebSocket sends events only inside snapshots; there are no separate event notification messages.
- Event endpoints return raw dicts and have no filtering by target, sentiment, or kind.
- Summary metrics do not include number of events.
- There are no tests for generated events or event effects.

Files:

- `backend/exchangelab/simulation/events.py`
- `backend/exchangelab/simulation/engine.py`
- `backend/exchangelab/runs/store.py`
- `frontend/src/pages/LiveRunPage.tsx`
- `frontend/src/pages/RunAnalysisPage.tsx`

## Verified Behavior

Backend tests currently pass:

```bash
uv run pytest
```

Result at assessment time: 7 passed.

Existing tests cover seeded repeatability, positive prices, snapshot shape, lifecycle controls, JSONL persistence, and summary generation. They do not cover regime transitions, generated events, event impact, or regime/event analytics.

## Implementation Target From Docs

The MVP docs require simple regimes and simple events with target, magnitude, duration, and decay. The broader simulation plan describes Phase 4 as:

- Market regimes.
- Markov regime switching.
- Market-wide events.
- Sector events.
- Stock-specific events.
- Event decay.
- Volatility and volume effects from events.

The WebUI-first requirements also require:

- Current regime in live state.
- Latest events in live state.
- Event list and regime timeline in saved-run analysis.
- Event and regime REST endpoints backed by persisted history, not live WebSocket buffers.

## Recommended Implementation Order

### 1. Tighten Event And Regime Schemas

Keep changes additive where possible so existing API consumers keep working.

Recommended event additions:

- `name`
- `sentiment`
- `volatility_impact`
- `volume_impact`
- `probability`
- `created_minute`
- `end_minute` or computed end from start plus duration
- `affected_targets` for expanded sector or stock exposure
- `template_id` or `source`

Recommended regime additions:

- `reason`
- `trigger_event_id`
- optional realized metrics can come later, not in the core segment row.

Do not add a large database migration layer yet. JSONL remains acceptable for this prototype.

### 2. Implement A Deterministic Event Engine

Build this in or near `backend/exchangelab/simulation/events.py`.

Minimum behavior:

- Generate events deterministically from the run seed.
- Respect `events_enabled`.
- Support market, sector, and stock targets.
- Use a small set of event templates.
- Give each generated event target type, target, sentiment, magnitude, duration, decay, volatility impact, and volume impact.
- Expose active effects for a given minute and target.
- Persist each event exactly once when it starts.

Practical approach:

- Add a `maybe_generate(minute_index, sectors, stocks, current_regime)` method.
- Call it at the start of `SimulationEngine.step()` before return, volatility, and volume calculations if events should affect the same minute.
- Have `events_starting_at()` return the generated events for that minute.
- Keep `active_impact()` deterministic and side-effect free.

Important ordering issue:

The current engine computes market return before reading `starting_events`. If generated events should affect the same minute, generation must happen before market return calculation. Otherwise document that events affect the next minute after they appear.

### 3. Apply Event Effects

Start with simple, explainable math:

- Return impact: decayed additive log-return impact.
- Volatility impact: multiplier applied while the event is active.
- Volume impact: multiplier applied while the event is active.
- Decay: linear or exponential, but keep it deterministic and testable.

Apply effects at these levels:

- Market event affects market return and can flow through sector and stock beta exposure.
- Sector event affects that sector and its stocks.
- Stock event affects only that stock.

Avoid complex cross-sector interpretation in the first pass. Add sector sensitivities after direct target effects are tested.

### 4. Implement A Regime Engine

Create a small `backend/exchangelab/simulation/regimes.py` module or keep it inside `engine.py` until it grows.

Minimum behavior:

- Evaluate regime transitions at day boundaries first.
- Use a Markov transition table by current regime.
- Keep transitions deterministic from the run seed.
- Close the previous `RegimeSegment` with `end_minute`.
- Append a new `RegimeSegment` when the regime changes.
- Persist newly opened regime segments, not just the initial segment.

Suggested initial transition table:

- `normal -> boom | recession | crash`
- `boom -> normal | crash`
- `recession -> recovery | crash`
- `crash -> recovery`
- `recovery -> normal | boom`
- `stagflation -> normal | recession`
- `high_volatility -> normal | crash`

Start with low transition probabilities so short default runs do not become noisy, but include a test configuration or helper that forces transitions.

### 5. Wire Persistence And APIs

Current persistence writes event rows during `append_step()` and initial regimes during `create_run()`. Regime changes need an append path.

Recommended storage changes:

- Add `RunStore.append_regime(run_id, regime)` or allow `append_step()` to receive a new regime segment.
- Persist a closed segment update carefully. JSONL is append-only, so either:
  - append closed segment rows and treat the latest row for a segment as authoritative, or
  - write `regimes.jsonl` as a rewritten small file because regime rows are low-volume.

Recommended API changes:

- Add response models for events and regimes.
- Consider optional filters for events: `target_type`, `target`, `kind`, `sentiment`, `from`, `to`.
- Keep endpoints backed by persisted data for terminal runs.

### 6. Update Summaries And Analysis

Backend summary should eventually include:

- `event_count`
- `regime_change_count`
- best and worst regime by return
- event count by kind or target type

Frontend should then expand:

- Live event feed: timestamp, name, target, sentiment, magnitude, duration.
- Saved event table: filter by target/kind/sentiment and sort by magnitude.
- Regime timeline: show closed segments with durations and avoid leaving completed runs as `open`.
- Market timeline: add event markers and regime shading after chart support is ready.

### 7. Add Focused Tests

Backend tests to add first:

- Seeded event generation is repeatable.
- `events_enabled=False` produces no generated events and no active impact.
- Active event impact decays over its duration and is zero outside its window.
- Market event changes market return path versus the same seed with events disabled.
- Sector event affects the target sector more than non-target sectors.
- Stock event affects only the target stock directly.
- Regime transitions follow allowed states.
- New regime segments close previous segments and persist to `regimes.jsonl`.
- A forced recession regime produces lower average returns than a forced boom regime over a controlled sample.

Frontend tests can remain lighter:

- Live page renders recent event metadata when snapshots contain events.
- Analysis page renders persisted event rows and regime rows from REST data.

## Suggested File Ownership For The Next Pass

Backend first:

- `backend/exchangelab/simulation/events.py`
- `backend/exchangelab/simulation/engine.py`
- `backend/exchangelab/simulation/models.py`
- `backend/exchangelab/runs/store.py`
- `backend/tests/test_simulation_engine.py`
- add `backend/tests/test_events.py`
- add `backend/tests/test_regimes.py`

Then API/frontend:

- `backend/exchangelab/api/routes.py`
- `frontend/src/api/types.ts`
- `frontend/src/pages/LiveRunPage.tsx`
- `frontend/src/pages/RunAnalysisPage.tsx`

## Key Constraints To Preserve

- WebUI remains the main workflow.
- Runs remain deterministic for a given seed and config.
- Live snapshots stay lightweight and do not stream full history.
- Saved-run analysis reads persisted data through REST endpoints.
- Keep architecture local and in-process.
- Avoid heavy realism or new infrastructure until this Phase 4 behavior works end to end.
