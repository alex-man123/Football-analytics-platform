import { fireEvent, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { describe, expect, test, vi } from "vitest";

import type { ErrorResponse } from "../api/client";
import type { components } from "../api/schema";
import { noAnswerYet, simulateFetch } from "../test/fetch";
import { SystemStatus } from "./SystemStatus";

// The simulated answers use the generated types, so they cannot differ from the backend.
type Health = components["schemas"]["HealthResponse"];

const HEALTHY: Health = { status: "ok", database: "ok" };
const WITHOUT_DATABASE: Health = { status: "degraded", database: "unavailable" };
const INTERNAL_ERROR: ErrorResponse = {
  error: { code: "internal_error", message: "Something went wrong", details: [] },
};

async function findValue(label: string) {
  return (await screen.findByText(label)).nextElementSibling?.textContent;
}

describe("the system works", () => {
  test("the API and the database are shown as working", async () => {
    const fetch = simulateFetch(async () => Response.json(HEALTHY));
    render(<SystemStatus />);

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
    render(<SystemStatus />);

    expect(await findValue("API")).toBe("Running");
    expect(await findValue("Database")).toBe("Unavailable");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test.each([
    ["the network fails", () => Promise.reject(new TypeError("Failed to fetch"))],
    // Vite answers 502 with an empty body when the API is stopped.
    ["the API is stopped behind Vite", async () => new Response(null, { status: 502 })],
  ])("the backend is not reachable when %s", async (_name, answer) => {
    simulateFetch(answer);
    render(<SystemStatus />);

    expect((await screen.findByRole("alert")).textContent).toContain("not reachable");
    expect(screen.queryByText("Running")).toBeNull();
    expect(screen.queryByText("Connected")).toBeNull();
  });

  test("an error of the API is not confused with a stopped API", async () => {
    simulateFetch(async () => Response.json(INTERNAL_ERROR, { status: 500 }));
    render(<SystemStatus />);

    const text = (await screen.findByRole("alert")).textContent;
    expect(text).toContain("answered with an error (HTTP 500)");
    expect(text).not.toContain("not reachable");
    expect(screen.queryByText("Running")).toBeNull();
  });
});

test("the status can be read again after a failure", async () => {
  let running = false;
  const fetch = simulateFetch(async () =>
    running ? Response.json(HEALTHY) : new Response(null, { status: 502 }),
  );
  render(<SystemStatus />);
  const button = await screen.findByRole("button", { name: "Try again" });
  running = true;
  fireEvent.click(button);

  expect(screen.getByRole("status").textContent).toContain("Checking");
  expect(await findValue("Database")).toBe("Connected");
  expect(screen.queryByRole("button")).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(2);
});

describe("the state is not known", () => {
  test("nothing is claimed before the answer arrives", () => {
    simulateFetch(noAnswerYet);
    render(<SystemStatus />);

    expect(screen.getByRole("heading", { name: "System status" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("Checking");
    expect(screen.queryByText("Database")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test.each([
    ["is not JSON", "<!doctype html>"],
    ["is empty", ""],
    ["is null", "null"],
    ["has no fields", "{}"],
    ["has an unknown value", '{"status": "ok", "database": "starting"}'],
  ])("nothing is claimed when the answer %s", async (_name, body) => {
    simulateFetch(async () => new Response(body, { status: 200 }));
    render(<SystemStatus />);

    expect((await screen.findByRole("alert")).textContent).toContain("not in the expected form");
    expect(screen.getByRole("heading", { name: "System status" })).toBeTruthy();
    expect(screen.queryByText("Running")).toBeNull();
    expect(screen.queryByText("Unavailable")).toBeNull();
  });

  test("a cancelled request is not shown as an error", async () => {
    const fetch = simulateFetch(noAnswerYet);
    // In development, React starts every effect twice and cancels the first one.
    render(<SystemStatus />, { wrapper: StrictMode });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    await new Promise((resolve) => setTimeout(resolve));

    expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(true);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("status")).toBeTruthy();
  });
});
