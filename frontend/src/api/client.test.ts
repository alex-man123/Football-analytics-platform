import { afterEach, beforeEach, describe, expect, expectTypeOf, test, vi } from "vitest";

import { noAnswerYet, simulateFetch } from "../test/fetch";
import { apiGet, buildUrl, type ApiData, type ErrorResponse } from "./client";
import type { components } from "./schema";

type Schemas = components["schemas"];

const LEAGUES: Schemas["LeagueItem"][] = [
  {
    code: "invented-league",
    name: "Invented League",
    country: "Nowhere",
    freshness: {
      status: "current",
      reasons: [],
      latest_result_at: null,
      missing_results: 0,
      imports: [],
    },
  },
];
const NOT_FOUND: ErrorResponse = {
  error: { code: "league_not_found", message: "League x does not exist.", details: [] },
};
const INVALID: ErrorResponse = {
  error: {
    code: "invalid_request",
    message: "The request is not valid.",
    details: [{ field: "limit", message: "Too large" }],
  },
};

const signal = new AbortController().signal;
const readLeagues = (cancel = signal) => apiGet("/api/v1/leagues", {}, cancel);
const unreachable = { kind: "problem", problem: { kind: "unreachable" } };

describe("a successful answer", () => {
  test("gives the data, unchanged", async () => {
    const fetch = simulateFetch(async () => Response.json(LEAGUES));

    expect(await readLeagues()).toEqual({ kind: "data", data: LEAGUES });
    expect(fetch).toHaveBeenCalledExactlyOnceWith("/api/v1/leagues", expect.anything());
  });

  test("503 is data where the contract says so, and an error elsewhere", async () => {
    const health: Schemas["HealthResponse"] = { status: "degraded", database: "unavailable" };
    simulateFetch(async () => Response.json(health, { status: 503 }));

    expect(await apiGet("/api/v1/health", {}, signal)).toEqual({ kind: "data", data: health });
    expect(await readLeagues()).toEqual({
      kind: "problem",
      problem: { kind: "http", status: 503, error: null },
    });
  });
});

describe("an error of the backend", () => {
  test.each([
    [404, NOT_FOUND],
    [422, INVALID],
    [500, NOT_FOUND],
    [503, NOT_FOUND],
    // Not a gateway: only the backend uses this form.
    [502, NOT_FOUND],
  ])("%i keeps the status, code and details", async (status, body) => {
    simulateFetch(async () => Response.json(body, { status }));

    expect(await readLeagues()).toEqual({
      kind: "problem",
      problem: { kind: "http", status, error: body.error },
    });
  });

  test.each([
    [500, "Internal Server Error"],
    [500, ""],
    [404, "null"],
    [400, "{}"],
    [422, '{"error": {"code": 7}}'],
    // Not even the content of a success makes an error a success.
    [500, JSON.stringify(LEAGUES)],
  ])("%i with the body %j is an error without details", async (status, body) => {
    simulateFetch(async () => new Response(body, { status }));

    expect(await readLeagues()).toEqual({
      kind: "problem",
      problem: { kind: "http", status, error: null },
    });
  });
});

describe("no answer from the backend", () => {
  test("the network fails", async () => {
    simulateFetch(() => Promise.reject(new TypeError("Failed to fetch")));
    expect(await readLeagues()).toEqual(unreachable);
  });

  test("the connection is lost in the middle of the answer", async () => {
    simulateFetch(async () => {
      const body = new ReadableStream({
        start(controller) {
          controller.enqueue(new TextEncoder().encode("[{"));
          controller.error(new TypeError("terminated"));
        },
      });
      return new Response(body, { status: 200 });
    });
    expect(await readLeagues()).toEqual(unreachable);
  });

  test.each([502, 504])("a proxy answers %i in its place", async (status) => {
    simulateFetch(async () => new Response(null, { status }));
    expect(await readLeagues()).toEqual(unreachable);
  });
});

describe("the time limit", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());

  /** Sends the headers at once and the body never, until the request is cancelled. */
  async function headersOnly(cancel: AbortSignal): Promise<Response> {
    const body = new ReadableStream({
      start(stream) {
        cancel.addEventListener("abort", () => stream.error(cancel.reason));
      },
    });
    return new Response(body, { status: 200 });
  }

  test.each([
    ["nothing arrives", noAnswerYet],
    ["the body does not arrive", headersOnly],
  ])("ends the request after exactly 15 seconds when %s", async (_name, answer) => {
    const fetch = simulateFetch(answer);
    const finished = vi.fn();
    const result = readLeagues();
    void result.then(finished);

    await vi.advanceTimersByTimeAsync(14_999);
    expect(finished).not.toHaveBeenCalled();
    expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    expect(finished).toHaveBeenCalledOnce();
    expect(await result).toEqual({ kind: "problem", problem: { kind: "timeout" } });
    // The browser must close the connection too, not only stop waiting.
    expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(true);
  });

  test("accepts an answer just before the limit", async () => {
    simulateFetch(async () => {
      await new Promise((resolve) => setTimeout(resolve, 14_999));
      return Response.json(LEAGUES);
    });
    const result = readLeagues();
    await vi.advanceTimersByTimeAsync(14_999);

    expect(await result).toEqual({ kind: "data", data: LEAGUES });
  });

  test.each([
    ["an answer", async () => Response.json(LEAGUES)],
    ["an error", async () => Response.json(NOT_FOUND, { status: 404 })],
    ["a lost connection", () => Promise.reject(new TypeError("Failed to fetch"))],
  ])("leaves no timer behind after %s", async (_name, answer) => {
    simulateFetch(answer);
    await readLeagues();

    expect(vi.getTimerCount()).toBe(0);
  });

  test("a request cancelled by the page is not a timeout, not even later", async () => {
    simulateFetch(noAnswerYet);
    const controller = new AbortController();
    const result = readLeagues(controller.signal);
    await vi.advanceTimersByTimeAsync(14_000);
    controller.abort();
    await vi.advanceTimersByTimeAsync(5_000);

    expect(await result).toEqual({ kind: "cancelled" });
    expect(vi.getTimerCount()).toBe(0);
  });

  test("is separate for each request", async () => {
    simulateFetch(noAnswerYet);
    const finished: string[] = [];
    void readLeagues().then(() => finished.push("first"));
    await vi.advanceTimersByTimeAsync(10_000);
    void readLeagues().then(() => finished.push("second"));

    await vi.advanceTimersByTimeAsync(5_000);
    expect(finished).toEqual(["first"]);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(finished).toEqual(["first", "second"]);
  });
});

describe("an unexpected answer", () => {
  test.each([
    ["", "answer"],
    ["<!doctype html>", "answer"],
    ["null", "answer"],
    ["{}", "answer"],
    ["[{}]", "answer[0].code"],
    [JSON.stringify(NOT_FOUND), "answer"],
  ])("200 with the body %j is not data", async (body, place) => {
    simulateFetch(async () => new Response(body, { status: 200 }));

    expect(await readLeagues()).toEqual({ kind: "problem", problem: { kind: "invalid", place } });
  });

  test("a successful status that the contract does not know is not data", async () => {
    simulateFetch(async () => new Response(null, { status: 204 }));

    expect(await readLeagues()).toEqual({
      kind: "problem",
      problem: { kind: "invalid", place: "status" },
    });
  });
});

describe("a cancelled request", () => {
  test("is not a problem when it was cancelled before the start", async () => {
    // Like the browser: fetch refuses at once.
    simulateFetch(async (cancel) => {
      cancel.throwIfAborted();
      return Response.json(LEAGUES);
    });
    expect(await readLeagues(AbortSignal.abort())).toEqual({ kind: "cancelled" });
  });

  test("is not a problem during the request", async () => {
    simulateFetch(noAnswerYet);
    const controller = new AbortController();
    const result = readLeagues(controller.signal);
    controller.abort();

    expect(await result).toEqual({ kind: "cancelled" });
  });

  test("is not a problem while the body arrives", async () => {
    const controller = new AbortController();
    simulateFetch(async (cancel) => {
      const body = new ReadableStream({
        start(stream) {
          cancel.addEventListener("abort", () => stream.error(cancel.reason));
        },
      });
      return new Response(body, { status: 200 });
    });
    const result = readLeagues(controller.signal);
    await new Promise((resolve) => setTimeout(resolve));
    controller.abort();

    expect(await result).toEqual({ kind: "cancelled" });
  });
});

describe("the address", () => {
  test("contains the parameters", () => {
    expect(buildUrl("/api/v1/matches/{match_id}", { path: { match_id: 7 } })).toBe(
      "/api/v1/matches/7",
    );
    expect(buildUrl("/api/v1/fixtures", { query: { league: "la-liga", offset: 0 } })).toBe(
      "/api/v1/fixtures?league=la-liga&offset=0",
    );
  });

  test("does not contain empty filters", () => {
    const query = { league: null, season: undefined };
    expect(buildUrl("/api/v1/fixtures", { query })).toBe("/api/v1/fixtures");
  });

  test("keeps special characters inside their parameter", () => {
    expect(buildUrl("/api/v1/teams", { query: { search: "a&limit=1 +é" } })).toBe(
      "/api/v1/teams?search=a%26limit%3D1+%2B%C3%A9",
    );
  });
});

// Checked by "npm run build", which refuses a line that should be an error but is not.
test("the types come from the contract", () => {
  expectTypeOf<ApiData<"/api/v1/leagues">>().toEqualTypeOf<Schemas["LeagueItem"][]>();
  expectTypeOf<ApiData<"/api/v1/health">>().toEqualTypeOf<Schemas["HealthResponse"]>();

  // @ts-expect-error The address does not exist.
  void (() => buildUrl("/api/v1/unknown", {}));
  // @ts-expect-error The ID of the match is missing.
  void (() => buildUrl("/api/v1/matches/{match_id}", {}));
  // @ts-expect-error The filter does not exist.
  void (() => buildUrl("/api/v1/fixtures", { query: { ligue: "la-liga" } }));
  // @ts-expect-error The filter is a number.
  void (() => buildUrl("/api/v1/fixtures", { query: { season: "2026/27" } }));
});
