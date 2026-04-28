import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api } from "../api/client";
import type { MarketPoint, RegimeSegment, RunMetadata, RunSummary, SectorPoint, SimulationEvent, StockPoint } from "../api/types";
import { LinePanel } from "../charts/LinePanel";

interface RunAnalysisPageProps {
  runId: string;
  onBack: () => void;
}

export function RunAnalysisPage({ runId, onBack }: RunAnalysisPageProps) {
  const [run, setRun] = useState<RunMetadata | null>(null);
  const [summary, setSummary] = useState<RunSummary | null>(null);
  const [market, setMarket] = useState<MarketPoint[]>([]);
  const [sectors, setSectors] = useState<SectorPoint[]>([]);
  const [stocks, setStocks] = useState<string[]>([]);
  const [selectedStock, setSelectedStock] = useState<string>("");
  const [stockHistory, setStockHistory] = useState<StockPoint[]>([]);
  const [events, setEvents] = useState<SimulationEvent[]>([]);
  const [regimes, setRegimes] = useState<RegimeSegment[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    load();
  }, [runId]);

  useEffect(() => {
    if (selectedStock) {
      api.getStockHistory(runId, selectedStock).then(setStockHistory).catch((err) => setError(String(err)));
    }
  }, [runId, selectedStock]);

  async function load() {
    setError(null);
    try {
      const [runData, summaryData, marketData, sectorData, symbols, eventData, regimeData] = await Promise.all([
        api.getRun(runId),
        api.getSummary(runId),
        api.getMarketHistory(runId),
        api.getSectorHistory(runId),
        api.getStocks(runId),
        api.getEvents(runId),
        api.getRegimes(runId)
      ]);
      setRun(runData);
      setSummary(summaryData);
      setMarket(marketData);
      setSectors(sectorData);
      setStocks(symbols);
      setEvents(eventData);
      setRegimes(regimeData);
      setSelectedStock((current) => current || symbols[0] || "");
    } catch (err) {
      setError(String(err));
    }
  }

  const marketRows = market.map((point) => ({
    label: String(point.minute_index),
    index: Number(point.index.toFixed(2))
  }));

  const sectorRows = useMemo(() => {
    const grouped = new Map<number, Record<string, string | number>>();
    sectors.forEach((sector) => {
      const row = grouped.get(sector.minute_index) ?? { label: String(sector.minute_index) };
      row[sector.name] = Number(sector.index.toFixed(2));
      grouped.set(sector.minute_index, row);
    });
    return [...grouped.values()];
  }, [sectors]);

  const sectorSeries = useMemo(() => {
    const names = [...new Set(sectors.map((sector) => sector.name))].slice(0, 5);
    const colors = ["#0f766e", "#9a3412", "#6d28d9", "#15803d", "#be123c"];
    return names.map((name, index) => ({ key: name, name, color: colors[index] }));
  }, [sectors]);

  const stockRows = stockHistory.map((point) => ({
    label: String(point.minute_index),
    price: Number(point.price.toFixed(2))
  }));

  return (
    <main className="page-grid">
      <nav className="top-nav">
        <button title="Back to runs" onClick={onBack}>
          <ArrowLeft size={17} />
        </button>
        <button title="Reload history" onClick={load}>
          <RefreshCw size={17} />
        </button>
      </nav>
      <section className="panel analysis-header">
        <div>
          <h1>{run?.config.name ?? runId}</h1>
          <span>{run?.status ?? "loading"}</span>
        </div>
        {summary && (
          <div className="summary-grid">
            <Metric label="Final index" value={summary.final_index.toFixed(2)} />
            <Metric label="Return" value={`${(summary.return_total * 100).toFixed(2)}%`} />
            <Metric label="High" value={summary.high_index.toFixed(2)} />
            <Metric label="Low" value={summary.low_index.toFixed(2)} />
            <Metric label="Best" value={summary.best_symbol ?? "-"} />
            <Metric label="Worst" value={summary.worst_symbol ?? "-"} />
            <Metric label="Events" value={String(summary.event_count)} />
            <Metric label="Regime changes" value={String(summary.regime_change_count)} />
          </div>
        )}
      </section>
      {error && <p className="error-text">{error}</p>}
      <div className="dashboard-grid">
        <LinePanel title="Full Market Timeline" data={marketRows} series={[{ key: "index", name: "Index", color: "#2563eb" }]} />
        <LinePanel title="Sector Comparison" data={sectorRows} series={sectorSeries} />
        <section className="panel selector-panel">
          <header className="panel-header">
            <h2>Stock Detail</h2>
            <select value={selectedStock} onChange={(event) => setSelectedStock(event.target.value)}>
              {stocks.map((symbol) => (
                <option value={symbol} key={symbol}>
                  {symbol}
                </option>
              ))}
            </select>
          </header>
        </section>
        <LinePanel title="Selected Stock Price" data={stockRows} series={[{ key: "price", name: selectedStock, color: "#0f766e" }]} />
        <section className="panel">
          <header className="panel-header">
            <h2>Event Table</h2>
            <span>{events.length}</span>
          </header>
          {events.length ? (
            <table>
              <tbody>
                {events.map((event) => (
                  <tr key={event.id}>
                    <th>{event.name || event.kind}</th>
                    <td>{event.target}</td>
                    <td>{event.start_minute}</td>
                    <td className={event.sentiment === "positive" ? "gain" : event.sentiment === "negative" ? "loss" : ""}>
                      {(event.magnitude * 100).toFixed(3)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="empty-state">No generated events were recorded.</p>
          )}
        </section>
        <section className="panel">
          <header className="panel-header">
            <h2>Regime Timeline</h2>
          </header>
          {regimes.map((regime) => (
            <div className="regime-row" key={`${regime.name}-${regime.start_minute}`}>
              <strong>{regime.name}</strong>
              <span>
                {regime.start_minute} - {regime.end_minute ?? "open"}
              </span>
              <span>drift {regime.drift_multiplier}</span>
              <span>vol {regime.volatility_multiplier}</span>
              <span>{regime.reason}</span>
            </div>
          ))}
        </section>
      </div>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
