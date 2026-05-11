import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Pause, Play, RefreshCw, SkipBack, SkipForward, StepBack, StepForward } from "lucide-react";
import { api } from "../api/client";
import type {
  HistoryCapabilities,
  HistoryInterval,
  MarketPoint,
  RegimeSegment,
  ReplayFrame,
  RunMetadata,
  RunSummary,
  SectorPoint,
  SimulationEvent,
  StockPoint
} from "../api/types";
import { LinePanel } from "../charts/LinePanel";

interface RunAnalysisPageProps {
  runId: string;
  onBack: () => void;
}

export function RunAnalysisPage({ runId, onBack }: RunAnalysisPageProps) {
  const [run, setRun] = useState<RunMetadata | null>(null);
  const [summary, setSummary] = useState<RunSummary | null>(null);
  const [capabilities, setCapabilities] = useState<HistoryCapabilities | null>(null);
  const [interval, setInterval] = useState<HistoryInterval>("minute");
  const [market, setMarket] = useState<MarketPoint[]>([]);
  const [sectors, setSectors] = useState<SectorPoint[]>([]);
  const [stocks, setStocks] = useState<string[]>([]);
  const [selectedStock, setSelectedStock] = useState<string>("");
  const [stockHistory, setStockHistory] = useState<StockPoint[]>([]);
  const [events, setEvents] = useState<SimulationEvent[]>([]);
  const [regimes, setRegimes] = useState<RegimeSegment[]>([]);
  const [replayInterval, setReplayInterval] = useState<HistoryInterval>("minute");
  const [replayCursor, setReplayCursor] = useState(0);
  const [replayPlaying, setReplayPlaying] = useState(false);
  const [replayFrame, setReplayFrame] = useState<ReplayFrame | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    load();
  }, [runId]);

  useEffect(() => {
    if (capabilities) {
      reloadHistory(interval, selectedStock).catch((err) => setError(String(err)));
    }
  }, [runId, interval, selectedStock, capabilities]);

  const replayMax = useMemo(() => {
    if (!run) return 0;
    if (replayInterval === "day") return Math.max(0, run.config.simulated_days - 1);
    if (replayInterval === "hour") return Math.max(0, run.config.simulated_days * 7 - 1);
    return run.total_minutes;
  }, [run, replayInterval]);

  useEffect(() => {
    if (!run || !capabilities) return;
    const symbols = selectedStock ? [selectedStock] : [];
    api.getReplayFrame(runId, Math.min(replayCursor, replayMax), replayInterval, symbols)
      .then(setReplayFrame)
      .catch((err) => setError(String(err)));
  }, [runId, run, capabilities, replayCursor, replayMax, replayInterval, selectedStock]);

  useEffect(() => {
    if (!replayPlaying) return;
    const timer = window.setInterval(() => {
      setReplayCursor((current) => Math.min(replayMax, current + 1));
    }, 750);
    return () => window.clearInterval(timer);
  }, [replayPlaying, replayMax]);

  async function load() {
    setError(null);
    try {
      const [runData, summaryData, capabilityData, symbols, eventData, regimeData] = await Promise.all([
        api.getRun(runId),
        api.getSummary(runId),
        api.getHistoryCapabilities(runId),
        api.getStocks(runId),
        api.getEvents(runId),
        api.getRegimes(runId)
      ]);
      const nextInterval = chooseDefaultInterval(runData, capabilityData.available_intervals.market);
      setRun(runData);
      setSummary(summaryData);
      setCapabilities(capabilityData);
      setInterval(nextInterval);
      setReplayInterval(chooseDefaultInterval(runData, capabilityData.available_intervals.stocks));
      setStocks(symbols);
      setEvents(eventData);
      setRegimes(regimeData);
      setSelectedStock(symbols[0] || "");
      setReplayCursor(0);
    } catch (err) {
      setError(String(err));
    }
  }

  async function reloadHistory(nextInterval: HistoryInterval, symbol: string) {
    const [marketData, sectorData, stockData] = await Promise.all([
      api.getMarketHistory(runId, historyLimit(nextInterval, "market"), nextInterval),
      api.getSectorHistory(runId, historyLimit(nextInterval, "sector"), nextInterval),
      symbol && capabilities?.available_intervals.stocks.includes(nextInterval)
        ? api.getStockHistory(runId, symbol, historyLimit(nextInterval, "stock"), nextInterval)
        : Promise.resolve([])
    ]);
    setMarket(marketData);
    setSectors(sectorData);
    setStockHistory(stockData);
  }

  const marketRows = market.map((point) => ({
    label: formatHistoryLabel(point, interval),
    index: Number(point.index.toFixed(2))
  }));

  const sectorRows = useMemo(() => {
    const grouped = new Map<number, Record<string, string | number>>();
    sectors.forEach((sector) => {
      const row = grouped.get(sector.minute_index) ?? { label: formatHistoryLabel(sector, interval) };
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
    label: formatHistoryLabel(point, interval),
    price: Number(point.price.toFixed(2))
  }));

  const marketIntervals = capabilities?.available_intervals.market ?? ["minute"];
  const stockIntervals = capabilities?.available_intervals.stocks ?? ["minute"];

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
            <Metric label="Storage" value={run?.storage_mode === "extreme_long" ? "Extreme" : "Full minute"} />
            <Metric label="Days" value={String(run?.config.simulated_days ?? summary.simulated_days)} />
            <Metric label="Events" value={String(summary.event_count)} />
            <Metric label="Regime changes" value={String(summary.regime_change_count)} />
          </div>
        )}
      </section>
      {error && <p className="error-text">{error}</p>}
      <section className="panel analysis-tools">
        <div>
          <strong>History interval</strong>
          <select value={interval} onChange={(event) => setInterval(event.target.value as HistoryInterval)}>
            {marketIntervals.map((value) => (
              <option value={value} key={value}>
                {intervalLabel(value)}
              </option>
            ))}
          </select>
        </div>
        {capabilities && !capabilities.minute_stock_history && (
          <p className="empty-state">Stock minute history is unavailable for this run. Stock detail uses hourly or daily aggregates.</p>
        )}
      </section>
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
          <p className="empty-state">Available stock intervals: {stockIntervals.map(intervalLabel).join(", ")}</p>
        </section>
        <LinePanel title="Selected Stock Price" data={stockRows} series={[{ key: "price", name: selectedStock, color: "#0f766e" }]} />
        <section className="panel replay-panel">
          <header className="panel-header">
            <h2>Replay</h2>
            <select
              value={replayInterval}
              onChange={(event) => {
                setReplayPlaying(false);
                setReplayCursor(0);
                setReplayInterval(event.target.value as HistoryInterval);
              }}
            >
              {(capabilities?.available_intervals.stocks ?? ["minute"]).map((value) => (
                <option value={value} key={value}>
                  {intervalLabel(value)}
                </option>
              ))}
            </select>
          </header>
          <div className="replay-controls">
            <button title="Jump to start" onClick={() => setReplayCursor(0)}>
              <SkipBack size={17} />
            </button>
            <button title="Step back" onClick={() => setReplayCursor((current) => Math.max(0, current - 1))}>
              <StepBack size={17} />
            </button>
            <button title={replayPlaying ? "Pause replay" : "Play replay"} onClick={() => setReplayPlaying((current) => !current)}>
              {replayPlaying ? <Pause size={17} /> : <Play size={17} />}
            </button>
            <button title="Step forward" onClick={() => setReplayCursor((current) => Math.min(replayMax, current + 1))}>
              <StepForward size={17} />
            </button>
            <button title="Jump to end" onClick={() => setReplayCursor(replayMax)}>
              <SkipForward size={17} />
            </button>
          </div>
          <input
            type="range"
            min={0}
            max={replayMax}
            value={Math.min(replayCursor, replayMax)}
            onChange={(event) => setReplayCursor(Number(event.target.value))}
          />
          <div className="summary-grid replay-summary">
            <Metric label="Cursor" value={`${Math.min(replayCursor, replayMax)} / ${replayMax}`} />
            <Metric label="Index" value={replayFrame?.market ? replayFrame.market.index.toFixed(2) : "-"} />
            <Metric label="Regime" value={replayFrame?.regime?.name ?? "-"} />
            <Metric label="Stock" value={replayFrame?.stocks[0] ? `${replayFrame.stocks[0].symbol} ${replayFrame.stocks[0].price.toFixed(2)}` : "-"} />
          </div>
        </section>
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

function chooseDefaultInterval(run: RunMetadata, intervals: HistoryInterval[]): HistoryInterval {
  if (run.config.simulated_days > 252 && intervals.includes("day")) return "day";
  if (run.storage_mode === "extreme_long" && intervals.includes("hour")) return "hour";
  return intervals[0] ?? "minute";
}

function historyLimit(interval: HistoryInterval, kind: "market" | "sector" | "stock") {
  if (interval === "day") return kind === "sector" ? 10000 : 5000;
  if (interval === "hour") return kind === "sector" ? 10000 : 5000;
  return kind === "sector" ? 5000 : 1500;
}

function formatHistoryLabel(point: MarketPoint | SectorPoint | StockPoint, interval: HistoryInterval) {
  if (interval === "day") return `D${point.day_index + 1}`;
  if (interval === "hour") return `D${point.day_index + 1} M${point.minute_index}`;
  if (point.day_index >= 252) return `Y${Math.floor(point.day_index / 252) + 1} D${(point.day_index % 252) + 1}`;
  return String(point.minute_index);
}

function intervalLabel(interval: HistoryInterval) {
  if (interval === "5m") return "5 minute";
  if (interval === "hour") return "Hourly";
  if (interval === "day") return "Daily";
  return "Minute";
}
