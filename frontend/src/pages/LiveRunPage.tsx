import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowLeft, History } from "lucide-react";
import { api } from "../api/client";
import type { MarketSnapshot, RunMetadata, SectorPoint } from "../api/types";
import { LinePanel } from "../charts/LinePanel";
import { RunControls } from "../components/RunControls";

const terminalStatuses = new Set(["stopped", "completed", "failed"]);

interface LiveRunPageProps {
  runId: string;
  onBack: () => void;
  onAnalysis: (runId: string) => void;
}

export function LiveRunPage({ runId, onBack, onAnalysis }: LiveRunPageProps) {
  const [run, setRun] = useState<RunMetadata | null>(null);
  const [snapshot, setSnapshot] = useState<MarketSnapshot | null>(null);
  const [marketBuffer, setMarketBuffer] = useState<Record<string, string | number>[]>([]);
  const [sectorBuffer, setSectorBuffer] = useState<Record<string, string | number>[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refreshRun = useCallback(async () => {
    const nextRun = await api.getRun(runId);
    setRun(nextRun);
    return nextRun;
  }, [runId]);

  useEffect(() => {
    refreshRun().catch((err) => setError(String(err)));
  }, [refreshRun]);

  useEffect(() => {
    let cancelled = false;
    const refreshIfMounted = async () => {
      try {
        const nextRun = await api.getRun(runId);
        if (!cancelled) {
          setRun(nextRun);
          if (terminalStatuses.has(nextRun.status)) {
            setError(null);
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(String(err));
        }
      }
    };
    const protocol = window.location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${protocol}://${window.location.host}/ws/runs/${runId}/live`);
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.type === "error") {
        if (message.message === "Run is not active") {
          refreshIfMounted();
        } else {
          setError(message.message);
        }
        return;
      }
      const next = message as MarketSnapshot;
      setSnapshot(next);
      setRun((current) =>
        current
          ? {
              ...current,
              status: next.status,
              minute_index: next.minute_index,
              config: { ...current.config, speed: next.speed }
            }
          : current
      );
      const market = next.market;
      if (market) {
        setMarketBuffer((current) =>
          [
            ...current,
            {
              label: String(next.minute_index),
              index: Number(market.index.toFixed(2)),
              volume: market.volume
            }
          ].slice(-900)
        );
      }
      if (next.sectors.length) {
        setSectorBuffer((current) => [...current, sectorRow(next.minute_index, next.sectors)].slice(-900));
      }
      if (terminalStatuses.has(next.status)) {
        refreshIfMounted();
      }
    };
    socket.onerror = () => setError("Live stream connection failed");
    socket.onclose = () => {
      refreshIfMounted();
    };
    return () => {
      cancelled = true;
      socket.close();
    };
  }, [runId]);

  const sectorSeries = useMemo(() => {
    const names = snapshot?.sectors.slice(0, 5).map((sector) => sector.name) ?? [];
    const colors = ["#0f766e", "#9a3412", "#6d28d9", "#15803d", "#be123c"];
    return names.map((name, index) => ({ key: name, name, color: colors[index] }));
  }, [snapshot]);

  async function refreshAfter(action: Promise<RunMetadata | unknown>) {
    try {
      await action;
      await refreshRun();
    } catch (err) {
      setError(String(err));
    }
  }

  if (!run) {
    return <main className="page-grid">{error ?? "Loading run..."}</main>;
  }

  return (
    <main className="page-grid">
      <nav className="top-nav">
        <button title="Back to runs" onClick={onBack}>
          <ArrowLeft size={17} />
        </button>
        <button title="Inspect saved history" onClick={() => onAnalysis(runId)}>
          <History size={17} />
        </button>
      </nav>
      <RunControls
        run={run}
        onPause={() => refreshAfter(api.pauseRun(runId))}
        onResume={() => refreshAfter(api.resumeRun(runId))}
        onStop={() => refreshAfter(api.stopRun(runId))}
        onStep={() => refreshAfter(api.stepRun(runId))}
        onSpeed={(speed) => refreshAfter(api.updateSpeed(runId, speed))}
      />
      {error && <p className="error-text">{error}</p>}
      <section className="snapshot-strip">
        <Metric label="Sim time" value={snapshot?.sim_time ? new Date(snapshot.sim_time).toLocaleString() : "pending"} />
        <Metric label="Minute" value={`${snapshot?.minute_index ?? run.minute_index} / ${run.total_minutes}`} />
        <Metric label="Day" value={`${(snapshot?.day_index ?? Math.floor(run.minute_index / 390)) + 1} / ${run.config.simulated_days}`} />
        <Metric label="Regime" value={snapshot?.regime ?? run.config.starting_regime} />
        <Metric label="Index" value={snapshot?.market ? snapshot.market.index.toFixed(2) : "100.00"} />
        <Metric label="Volatility" value={snapshot?.market ? `${(snapshot.market.volatility * 100).toFixed(2)}%` : "0.00%"} />
        <Metric label="Volume" value={snapshot?.market ? snapshot.market.volume.toLocaleString() : "0"} />
      </section>
      <div className="dashboard-grid">
        <LinePanel title="Market Index" data={marketBuffer} series={[{ key: "index", name: "Index", color: "#2563eb" }]} />
        <LinePanel title="Sector Indices" data={sectorBuffer} series={sectorSeries} />
        <section className="panel">
          <header className="panel-header">
            <h2>Watchlist</h2>
          </header>
          <table>
            <tbody>
              {snapshot?.watchlist.map((stock) => (
                <tr key={stock.symbol}>
                  <th>{stock.symbol}</th>
                  <td>{stock.price.toFixed(2)}</td>
                  <td className={stock.return_day >= 0 ? "gain" : "loss"}>{percent(stock.return_day)}</td>
                  <td>{stock.volume.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="panel split-table">
          <div>
            <h2>Top gainers</h2>
            {snapshot?.top_gainers.map((stock) => (
              <p key={stock.symbol}>
                <strong>{stock.symbol}</strong> <span className="gain">{percent(stock.return_day)}</span>
              </p>
            ))}
          </div>
          <div>
            <h2>Top losers</h2>
            {snapshot?.top_losers.map((stock) => (
              <p key={stock.symbol}>
                <strong>{stock.symbol}</strong> <span className="loss">{percent(stock.return_day)}</span>
              </p>
            ))}
          </div>
        </section>
        <section className="panel event-panel">
          <header className="panel-header">
            <h2>Events</h2>
            <span>{snapshot?.recent_events.length ?? 0}</span>
          </header>
          {snapshot?.recent_events.length ? (
            snapshot.recent_events.map((event) => (
              <p key={event.id}>
                <strong>{event.name || event.kind}</strong> {event.target_type}:{event.target}{" "}
                <span className={event.sentiment === "positive" ? "gain" : event.sentiment === "negative" ? "loss" : ""}>
                  {percent(event.magnitude)}
                </span>
              </p>
            ))
          ) : (
            <p className="empty-state">No generated events in the recent window.</p>
          )}
        </section>
      </div>
    </main>
  );
}

function sectorRow(minute: number, sectors: SectorPoint[]) {
  const row: Record<string, string | number> = { label: String(minute) };
  sectors.slice(0, 5).forEach((sector) => {
    row[sector.name] = Number(sector.index.toFixed(2));
  });
  return row;
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function percent(value: number) {
  return `${(value * 100).toFixed(2)}%`;
}
