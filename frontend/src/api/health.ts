// Mirrors HealthResponse in backend/app/schemas/health.py.
export interface HealthResponse {
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
}

export async function fetchHealth(signal: AbortSignal): Promise<HealthResponse> {
  const response = await fetch("/api/v1/health", { signal });
  // 503 is a valid answer: the API is running, but the database is not reachable.
  if (!response.ok && response.status !== 503) {
    throw new Error(`Health check failed with HTTP ${response.status}`);
  }
  return (await response.json()) as HealthResponse;
}
