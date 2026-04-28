import { Pause, Play, SkipForward, Square, Zap } from "lucide-react";
import type { RunMetadata, Speed } from "../api/types";

interface RunControlsProps {
  run: RunMetadata;
  onPause: () => void;
  onResume: () => void;
  onStop: () => void;
  onStep: () => void;
  onSpeed: (speed: Speed) => void;
}

export function RunControls({ run, onPause, onResume, onStop, onStep, onSpeed }: RunControlsProps) {
  const terminal = ["stopped", "completed", "failed"].includes(run.status);
  const progress = run.total_minutes ? Math.round((run.minute_index / run.total_minutes) * 100) : 0;

  return (
    <section className="control-strip">
      <div>
        <span className={`status-dot status-${run.status}`} />
        <strong>{run.config.name}</strong>
        <span className="muted">{run.status}</span>
      </div>
      <div className="progress-shell" aria-label="simulation progress">
        <span style={{ width: `${Math.min(100, progress)}%` }} />
      </div>
      <div className="icon-group">
        <button title="Resume" onClick={onResume} disabled={run.status !== "paused"}>
          <Play size={17} />
        </button>
        <button title="Pause" onClick={onPause} disabled={run.status !== "running"}>
          <Pause size={17} />
        </button>
        <button title="Step one minute" onClick={onStep} disabled={run.status !== "paused"}>
          <SkipForward size={17} />
        </button>
        <button title="Stop" onClick={onStop} disabled={terminal}>
          <Square size={17} />
        </button>
      </div>
      <label className="speed-select">
        <Zap size={15} />
        <select value={run.config.speed} onChange={(event) => onSpeed(event.target.value as Speed)} disabled={terminal}>
          <option value="1x">1x</option>
          <option value="10x">10x</option>
          <option value="100x">100x</option>
          <option value="max">max</option>
        </select>
      </label>
    </section>
  );
}
