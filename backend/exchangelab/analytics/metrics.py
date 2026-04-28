from __future__ import annotations

from exchangelab.simulation.models import RunStatus, RunSummary, StockPoint


def summarize_run(
    run_id: str,
    status: RunStatus,
    simulated_days: int,
    market_rows: list[dict],
    stock_rows: list[dict],
    event_rows: list[dict],
    regime_rows: list[dict],
    stock_count: int,
) -> RunSummary:
    if not market_rows:
        return RunSummary(
            run_id=run_id,
            status=status,
            simulated_minutes=0,
            simulated_days=simulated_days,
            final_index=100.0,
            return_total=0.0,
            high_index=100.0,
            low_index=100.0,
            total_volume=0,
            stock_count=stock_count,
            event_count=len(event_rows),
            regime_change_count=_regime_change_count(regime_rows),
        )

    final_market = market_rows[-1]
    latest_minute = final_market["minute_index"]
    latest_stocks = [
        StockPoint.model_validate(row)
        for row in stock_rows
        if row.get("minute_index") == latest_minute
    ]
    best = max(latest_stocks, key=lambda point: point.return_total, default=None)
    worst = min(latest_stocks, key=lambda point: point.return_total, default=None)

    return RunSummary(
        run_id=run_id,
        status=status,
        simulated_minutes=latest_minute,
        simulated_days=simulated_days,
        final_index=float(final_market["index"]),
        return_total=float(final_market["return_total"]),
        high_index=max(float(row["index"]) for row in market_rows),
        low_index=min(float(row["index"]) for row in market_rows),
        total_volume=sum(int(row["volume"]) for row in market_rows),
        stock_count=stock_count,
        best_symbol=best.symbol if best else None,
        worst_symbol=worst.symbol if worst else None,
        event_count=len(event_rows),
        regime_change_count=_regime_change_count(regime_rows),
    )


def _regime_change_count(regime_rows: list[dict]) -> int:
    return len(
        {int(row["start_minute"]) for row in regime_rows if int(row["start_minute"]) > 0}
    )
