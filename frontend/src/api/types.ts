export type RunStatus =
  | "created"
  | "running"
  | "paused"
  | "stopping"
  | "stopped"
  | "completed"
  | "failed";

export type Speed = "1x" | "10x" | "100x" | "max";
export type StorageMode = "full_minute" | "extreme_long";
export type HistoryInterval = "minute" | "5m" | "hour" | "day";
export type RegimeName =
  | "normal"
  | "boom"
  | "recession"
  | "crash"
  | "recovery"
  | "stagflation"
  | "high_volatility";

export interface RunConfig {
  name: string;
  seed: number;
  stock_count: number;
  simulated_days: number;
  starting_regime: RegimeName;
  speed: Speed;
  events_enabled: boolean;
  start_paused: boolean;
}

export interface RunMetadata {
  run_id: string;
  config: RunConfig;
  status: RunStatus;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  minute_index: number;
  total_minutes: number;
  storage_mode: StorageMode;
  available_intervals: HistoryInterval[];
  minute_stock_history: boolean;
  summary: Record<string, string | number | boolean | null> | null;
}

export interface MarketPoint {
  sim_time: string;
  minute_index: number;
  day_index: number;
  index: number;
  return_day: number;
  return_total: number;
  volatility: number;
  volume: number;
}

export interface SectorPoint extends MarketPoint {
  name: string;
}

export interface WatchlistPoint {
  symbol: string;
  price: number;
  return_day: number;
  volume: number;
}

export interface StockPoint {
  sim_time: string;
  minute_index: number;
  day_index: number;
  symbol: string;
  sector: string;
  price: number;
  return_day: number;
  return_total: number;
  volume: number;
}

export interface SimulationEvent {
  id: string;
  kind: string;
  target_type: string;
  target: string;
  start_minute: number;
  duration_minutes: number;
  magnitude: number;
  decay: number;
  description: string;
  name: string;
  sentiment: "positive" | "negative" | "neutral";
  volatility_impact: number;
  volume_impact: number;
  probability: number;
  created_minute: number | null;
  end_minute: number | null;
  affected_targets: string[];
  template_id: string | null;
  source: string;
}

export interface RegimeSegment {
  name: RegimeName;
  start_minute: number;
  end_minute: number | null;
  drift_multiplier: number;
  volatility_multiplier: number;
  reason: string;
  trigger_event_id: string | null;
}

export interface MarketSnapshot {
  type: "market_snapshot";
  run_id: string;
  status: RunStatus;
  speed: Speed;
  sim_time: string | null;
  minute_index: number;
  day_index: number;
  regime: RegimeName;
  market: MarketPoint | null;
  sectors: SectorPoint[];
  watchlist: WatchlistPoint[];
  top_gainers: WatchlistPoint[];
  top_losers: WatchlistPoint[];
  recent_events: SimulationEvent[];
}

export interface RunSummary {
  run_id: string;
  status: RunStatus;
  simulated_minutes: number;
  simulated_days: number;
  final_index: number;
  return_total: number;
  high_index: number;
  low_index: number;
  total_volume: number;
  stock_count: number;
  best_symbol: string | null;
  worst_symbol: string | null;
  event_count: number;
  regime_change_count: number;
  storage_mode: StorageMode;
}

export interface HistoryCapabilities {
  run_id: string;
  storage_mode: StorageMode;
  simulated_days: number;
  available_intervals: {
    market: HistoryInterval[];
    sectors: HistoryInterval[];
    stocks: HistoryInterval[];
  };
  minute_stock_history: boolean;
  replay: Record<HistoryInterval, boolean>;
}

export interface ReplayFrame {
  run_id: string;
  cursor: number;
  interval: HistoryInterval;
  market: MarketPoint | null;
  sectors: SectorPoint[];
  stocks: StockPoint[];
  events: SimulationEvent[];
  regime: RegimeSegment | null;
  storage_mode: StorageMode;
  minute_stock_history: boolean;
}
