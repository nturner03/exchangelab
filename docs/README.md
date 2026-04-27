# ExchangeLab Documentation

Start here before implementing ExchangeLab.

ExchangeLab is a personal-scale stock market simulation prototype. The main user entry point should be the WebUI: users should create simulation runs, pause and resume them, stop them, inspect live state, and review saved past runs from the browser. CLI scripts may exist for development and tests, but they should not become the primary product workflow.

## Recommended Reading Order

1. [Implementation Handoff](implementation_handoff.md) - concrete MVP build plan for the next Codex agent.
2. [WebUI-First Requirements](webui_first_requirements.md) - required browser workflows, API surface, and live inspection behavior.
3. [Personal Prototype Scope](personal_prototype_scope.md) - what to build now and what to defer.
4. [Realistic Stock Market Simulation Plan](realistic_stock_market_simulation_plan.md) - broader long-term simulation vision and model ideas.

## Current Repository State

At the time these docs were written, the repository contains documentation only. There is no application code, package configuration, test suite, backend entrypoint, or frontend entrypoint yet.

## Implementation North Star

Build the smallest cohesive vertical slice:

- A FastAPI backend that owns simulation runs.
- A React WebUI that is the main control and inspection surface.
- A deterministic simulation engine that can run, pause, resume, stop, and persist history.
- A WebSocket stream that publishes lightweight snapshots for smooth live charts.
- Saved-run analysis views that load persisted history and summary metrics independently from live spectating.

Prefer simple local-process architecture until the prototype proves it needs more. Avoid queues, distributed workers, auth, multi-user tenancy, cloud deployment, and enterprise observability in the first implementation.
