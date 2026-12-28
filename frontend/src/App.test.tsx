import { render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { describe, expect, test, vi } from "vitest";

import type { components } from "./api/schema";
import App from "./App";

// The simulated answers use the generated types, so they cannot differ from the backend.
type Health = components["schemas"]["HealthResponse"];
type ApiError = components["schemas"]["ErrorResponse"];

const HEALTHY: Health = { status: "ok", database: "ok" };
const WITHOUT_DATABASE: Health = { status: "degraded", database: "unavailable" };
const INTERNAL_ERROR: ApiError = {
  error: { code: "internal_error", message: "Something went wrong", details: [] },
};

function simulateFetch(answer: (signal: AbortSignal) => Promise<Response>) {
  const fetch = vi.fn((_url: string, options: { signal: AbortSignal }) => answer(options.signal));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

/** Like a real request: it waits, and fails only when it is cancelled. */
function noAnswerYet(signal: AbortSignal): Promise<Response> {
  return new Promise((_resolve, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason));
  });
}

async function findValue(label: string) {
  return (await screen.findByText(label)).nextElementSibling?.textContent;
}

describe("the system works", () => {
  test("the API and the database are shown as working", async () => {
    const fetch = simulateFetch(async () => Response.json(HEALTHY));
    render(<App />);

    expect(await findValue("API")).toBe("Running");
    expect(await findValue("Database")).toBe("Connected");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(fetch).toHaveBeenCalledExactlyOnceWith("/api/v1/health", expect.anything());
  });
});

describe("the system does not work", () => {
  test("a stopped database is not confused with a stopped API", async () => {
    simulateFetch(async () => Response.json(WITHOUT_DATABASE, { status: 503 }));
    render(<App />);

    expect(await findValue("API")).toBe("Running");
    expect(await findValue("Database")).toBe("Unavailable");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test.each([
    ["the network fails", () => Promise.reject(new TypeError("Failed to fetch"))],
    // Vite answers 502 with an empty body when the API is stopped.
    ["the API is stopped behind Vite", async () => new Response(null, { status: 502 })],
    ["the API fails", async () => Response.json(INTERNAL_ERROR, { status: 500 })],
  ])("an error is shown when %s", async (_name, answer) => {
    simulateFetch(answer);
    render(<App />);

    expect((await screen.findByRole("alert")).textContent).toContain("not reachable");
    expect(screen.queryByText("Running")).toBeNull();
    expect(screen.queryByText("Connected")).toBeNull();
  });
});

describe("the state is not known", () => {
  test("nothing is claimed before the answer arrives", () => {
    simulateFetch(noAnswerYet);
    render(<App />);

    expect(screen.getByRole("heading", { name: "System status" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("Checking");
    expect(screen.queryByText("Database")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("an answer that is not JSON is never shown as working", async () => {
    simulateFetch(async () => new Response("<!doctype html>", { status: 200 }));
    render(<App />);

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByText("Running")).toBeNull();
  });

  test("a cancelled request is not shown as an error", async () => {
    const fetch = simulateFetch(noAnswerYet);
    // In development, React starts every effect twice and cancels the first one.
    render(<App />, { wrapper: StrictMode });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    await new Promise((resolve) => setTimeout(resolve));

    expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(true);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status")).toBeTruthy();
  });
});
