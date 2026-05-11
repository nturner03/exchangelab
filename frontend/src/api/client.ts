import type {
  HistoryCapabilities,
  HistoryInterval,
  MarketPoint,
  MarketSnapshot,
  RegimeSegment,
  ReplayFrame,
  RunConfig,
  RunMetadata,
  RunSummary,
  SectorPoint,
  SimulationEvent,
  Speed,
  StockPoint
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init
  });
  if (!response.ok) {
    const detail = await response.text();
    let message = detail || response.statusText;
    try {
      const parsed = JSON.parse(detail);
      message = typeof parsed.detail === "string" ? parsed.detail : parsed.detail?.message || message;
    } catch {
      // Keep the raw response text when the backend did not return JSON.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function historyQuery(limit: number, interval?: HistoryInterval) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (interval) params.set("interval", interval);
  return params.toString();
}

export const api = {
  listRuns: () => request<RunMetadata[]>("/api/runs"),
  getRun: (runId: string) => request<RunMetadata>(`/api/runs/${runId}`),
  createRun: (config: RunConfig) =>
    request<RunMetadata>("/api/runs", { method: "POST", body: JSON.stringify(config) }),
  pauseRun: (runId: string) => request<RunMetadata>(`/api/runs/${runId}/pause`, { method: "POST" }),
  resumeRun: (runId: string) => request<RunMetadata>(`/api/runs/${runId}/resume`, { method: "POST" }),
  stopRun: (runId: string) => request<RunMetadata>(`/api/runs/${runId}/stop`, { method: "POST" }),
  stepRun: (runId: string) => request<MarketSnapshot>(`/api/runs/${runId}/step`, { method: "POST" }),
  updateSpeed: (runId: string, speed: Speed) =>
    request<RunMetadata>(`/api/runs/${runId}/speed`, {
      method: "PATCH",
      body: JSON.stringify({ speed })
    }),
  deleteRun: (runId: string) => request<void>(`/api/runs/${runId}`, { method: "DELETE" }),
  getSummary: (runId: string) => request<RunSummary>(`/api/runs/${runId}/summary`),
  getHistoryCapabilities: (runId: string) =>
    request<HistoryCapabilities>(`/api/runs/${runId}/history-capabilities`),
  getMarketHistory: (runId: string, limit = 1500, interval?: HistoryInterval) =>
    request<MarketPoint[]>(`/api/runs/${runId}/market-history?${historyQuery(limit, interval)}`),
  getSectorHistory: (runId: string, limit = 5000, interval?: HistoryInterval) =>
    request<SectorPoint[]>(`/api/runs/${runId}/sector-history?${historyQuery(limit, interval)}`),
  getStocks: (runId: string) => request<string[]>(`/api/runs/${runId}/stocks`),
  getStockHistory: (runId: string, symbol: string, limit = 1500, interval?: HistoryInterval) =>
    request<StockPoint[]>(`/api/runs/${runId}/stocks/${symbol}/history?${historyQuery(limit, interval)}`),
  getEvents: (runId: string) => request<SimulationEvent[]>(`/api/runs/${runId}/events`),
  getRegimes: (runId: string) => request<RegimeSegment[]>(`/api/runs/${runId}/regimes`),
  getReplayFrame: (runId: string, cursor: number, interval: HistoryInterval, symbols: string[]) => {
    const params = new URLSearchParams({ cursor: String(cursor), interval });
    if (symbols.length) params.set("symbols", symbols.join(","));
    return request<ReplayFrame>(`/api/runs/${runId}/replay-frame?${params.toString()}`);
  }
};
