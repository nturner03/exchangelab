import { useEffect, useState } from "react";
import { BarChart3, History, Play } from "lucide-react";
import { api } from "../api/client";
import type { RegimeName, RunConfig, RunMetadata, Speed } from "../api/types";

const defaultConfig: RunConfig = {
  name: "Synthetic market run",
  seed: 7,
  stock_count: 40,
  simulated_days: 5,
  starting_regime: "normal",
  speed: "10x",
  events_enabled: true,
  start_paused: false
};

interface RunsPageProps {
  onOpenLive: (runId: string) => void;
  onOpenAnalysis: (runId: string) => void;
}

export function RunsPage({ onOpenLive, onOpenAnalysis }: RunsPageProps) {
  const [runs, setRuns] = useState<RunMetadata[]>([]);
  const [config, setConfig] = useState<RunConfig>(defaultConfig);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listRuns().then(setRuns).catch((err) => setError(String(err)));
  }, []);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const run = await api.createRun(config);
      setRuns((current) => [run, ...current]);
      onOpenLive(run.run_id);
    } catch (err) {
      setError(String(err));
    }
  }

  return (
    <main className="page-grid runs-layout">
      <section className="panel create-panel">
        <header className="panel-header">
          <h1>ExchangeLab</h1>
          <span>Market simulator</span>
        </header>
        <form className="form-grid" onSubmit={submit}>
          <label>
            Run name
            <input value={config.name} onChange={(event) => setConfig({ ...config, name: event.target.value })} />
          </label>
          <label>
            Seed
            <input
              type="number"
              value={config.seed}
              onChange={(event) => setConfig({ ...config, seed: Number(event.target.value) })}
            />
          </label>
          <label>
            Stocks
            <input
              type="number"
              min={5}
              max={200}
              value={config.stock_count}
              onChange={(event) => setConfig({ ...config, stock_count: Number(event.target.value) })}
            />
          </label>
          <label>
            Days
            <input
              type="number"
              min={1}
              max={252}
              value={config.simulated_days}
              onChange={(event) => setConfig({ ...config, simulated_days: Number(event.target.value) })}
            />
          </label>
          <label>
            Regime
            <select
              value={config.starting_regime}
              onChange={(event) => setConfig({ ...config, starting_regime: event.target.value as RegimeName })}
            >
              <option value="normal">normal</option>
              <option value="boom">boom</option>
              <option value="recession">recession</option>
              <option value="crash">crash</option>
              <option value="recovery">recovery</option>
              <option value="stagflation">stagflation</option>
              <option value="high_volatility">high volatility</option>
            </select>
          </label>
          <label>
            Speed
            <select value={config.speed} onChange={(event) => setConfig({ ...config, speed: event.target.value as Speed })}>
              <option value="1x">1x</option>
              <option value="10x">10x</option>
              <option value="100x">100x</option>
              <option value="max">max</option>
            </select>
          </label>
          <label className="toggle-row">
            <input
              type="checkbox"
              checked={config.events_enabled}
              onChange={(event) => setConfig({ ...config, events_enabled: event.target.checked })}
            />
            Events enabled
          </label>
          <label className="toggle-row">
            <input
              type="checkbox"
              checked={config.start_paused}
              onChange={(event) => setConfig({ ...config, start_paused: event.target.checked })}
            />
            Start paused
          </label>
          <button className="primary-button" type="submit">
            <Play size={17} />
            Start run
          </button>
        </form>
        {error && <p className="error-text">{error}</p>}
      </section>

      <section className="panel runs-panel">
        <header className="panel-header">
          <h2>Runs</h2>
          <History size={18} />
        </header>
        <div className="run-list">
          {runs.map((run) => (
            <article className="run-row" key={run.run_id}>
              <div>
                <strong>{run.config.name}</strong>
                <span>{run.run_id}</span>
              </div>
              <div className="run-meta">
                <span>{run.status}</span>
                <span>
                  {run.minute_index}/{run.total_minutes}
                </span>
              </div>
              <div className="icon-group">
                {!["completed", "stopped", "failed"].includes(run.status) && (
                  <button title="Open live run" onClick={() => onOpenLive(run.run_id)}>
                    <BarChart3 size={17} />
                  </button>
                )}
                <button title="Inspect history" onClick={() => onOpenAnalysis(run.run_id)}>
                  <History size={17} />
                </button>
              </div>
            </article>
          ))}
          {runs.length === 0 && <p className="empty-state">No runs yet.</p>}
        </div>
      </section>
    </main>
  );
}
