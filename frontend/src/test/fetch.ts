import { vi } from "vitest";

import type { components } from "../api/schema";

/** Replaces the network. Every answer in the tests is simulated. */
export function simulateFetch(answer: (signal: AbortSignal, url: string) => Promise<Response>) {
  const fetch = vi.fn((url: string, options: { signal: AbortSignal }) =>
    answer(options.signal, url),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

/** Like a real request: it waits, and fails only when it is cancelled. */
export function noAnswerYet(signal: AbortSignal): Promise<Response> {
  return new Promise((_resolve, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason));
  });
}

type Schemas = components["schemas"];

/** A league that does not exist, with data that is up to date unless the test says otherwise. */
export function inventedLeague(
  name: string,
  freshness: Partial<Schemas["Freshness"]> = {},
): Schemas["LeagueItem"] {
  return {
    code: name.toLowerCase().replaceAll(" ", "-"),
    name,
    country: "Nowhere",
    freshness: {
      status: "current",
      reasons: [],
      latest_result_at: "2030-03-02T15:00:00Z",
      missing_results: 0,
      imports: [{ provider: "invented", last_import_at: "2030-03-03T08:00:00Z" }],
      ...freshness,
    },
  };
}

/** The two addresses that the application reads once, when it opens. */
export const READ_AT_START = ["/api/v1/leagues", "/api/v1/health"];

/** A backend that works. It answers only these two addresses. */
export function simulateBackend(leagues = [inventedLeague("Invented League")]) {
  const health: Schemas["HealthResponse"] = { status: "ok", database: "ok" };
  return simulateFetch(async (_signal, url) => {
    if (url === "/api/v1/health") return Response.json(health);
    if (url === "/api/v1/leagues") return Response.json(leagues);
    throw new Error(`No simulated answer for ${url}`);
  });
}
