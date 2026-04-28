import type {
  MarketPoint,
  MarketSnapshot,
  RegimeSegment,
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
    throw new Error(detail || response.statusText);
  }
  return response.json() as Promise<T>;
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
  getSummary: (runId: string) => request<RunSummary>(`/api/runs/${runId}/summary`),
  getMarketHistory: (runId: string, limit = 1500) =>
    request<MarketPoint[]>(`/api/runs/${runId}/market-history?limit=${limit}`),
  getSectorHistory: (runId: string, limit = 5000) =>
    request<SectorPoint[]>(`/api/runs/${runId}/sector-history?limit=${limit}`),
  getStocks: (runId: string) => request<string[]>(`/api/runs/${runId}/stocks`),
  getStockHistory: (runId: string, symbol: string, limit = 1500) =>
    request<StockPoint[]>(`/api/runs/${runId}/stocks/${symbol}/history?limit=${limit}`),
  getEvents: (runId: string) => request<SimulationEvent[]>(`/api/runs/${runId}/events`),
  getRegimes: (runId: string) => request<RegimeSegment[]>(`/api/runs/${runId}/regimes`)
};
