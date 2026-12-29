import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

import openapi from "../../openapi.json";
import { useApi } from "../api/useApi";
import { inventedLeague, noAnswerYet, simulateBackend, simulateFetch } from "../test/fetch";
import { FreshnessBanner } from "./FreshnessBanner";

type League = ReturnType<typeof inventedLeague>;

/** The layout reads the leagues in the same way. */
function Banner() {
  return <FreshnessBanner state={useApi("/api/v1/leagues", {})} />;
}

function missing(count: number): Partial<League["freshness"]> {
  return { status: "outdated", reasons: ["missing_results"], missing_results: count };
}

/** Shows the banner and waits for the answer. */
async function show(...leagues: League[]) {
  const fetch = simulateBackend(leagues);
  const view = render(<Banner />);
  await vi.waitFor(() => expect(screen.queryByText(/Checking/)).toBeNull());
  return { fetch, ...view };
}
const lines = () => screen.getAllByRole("listitem").map((item) => item.textContent);

describe("outdated data", () => {
  test("names every outdated league, with its own numbers", async () => {
    const { fetch } = await show(
      inventedLeague("First League", { ...missing(101), latest_result_at: "2030-02-20T19:00:00Z" }),
      inventedLeague("Second League", { ...missing(7), latest_result_at: "2030-01-05T15:30:00Z" }),
    );

    expect(lines()).toEqual([
      "First League: Latest result: 20 Feb 2030. 101 results are overdue or in conflict.",
      "Second League: Latest result: 5 Jan 2030. 7 results are overdue or in conflict.",
    ]);
    expect(screen.getByText(/predictions for these leagues/)).toBeTruthy();
    expect(fetch).toHaveBeenCalledExactlyOnceWith("/api/v1/leagues", expect.anything());
  });

  test("does not name a league that is up to date", async () => {
    await show(inventedLeague("Good League"), inventedLeague("Old League", missing(1)));

    expect(lines()).toEqual([
      "Old League: Latest result: 2 Mar 2030. 1 result is overdue or in conflict.",
    ]);
    expect(screen.queryByText(/Good League/)).toBeNull();
    expect(screen.getByText(/predictions for this league/)).toBeTruthy();
    expect(screen.getByRole("region", { name: "Data freshness" })).toBeTruthy();
  });

  test("says that it is a warning in words, in a named region", async () => {
    await show(inventedLeague("Old League", missing(2)));

    const region = screen.getByRole("region", { name: "Data freshness" });
    expect(region.contains(screen.getByText("Warning: data is not up to date"))).toBe(true);
    // Read aloud when it appears, without interrupting like an error.
    expect(screen.getByRole("status").textContent).toContain("Old League");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("the reasons of the API", () => {
  test.each<[Partial<League["freshness"]>, string]>([
    [
      { reasons: ["no_known_results"], latest_result_at: null },
      "Old League: No result is known.",
    ],
    [
      { reasons: ["no_recent_import"] },
      "Old League: Latest result: 2 Mar 2030. " +
        "No upcoming match is known, and no data was imported recently.",
    ],
    [
      {
        reasons: ["no_known_results", "missing_results", "no_recent_import"],
        latest_result_at: null,
        missing_results: 4,
        imports: [],
      },
      "Old League: No result is known. 4 results are overdue or in conflict. " +
        "No upcoming match is known, and no data was imported recently.",
    ],
    // Not expected from the backend. Even so, nothing is invented and the league stays visible.
    [{ reasons: [], latest_result_at: null }, "Old League: "],
  ])("%j", async (freshness, text) => {
    await show(inventedLeague("Old League", { status: "outdated", ...freshness }));

    expect(lines()).toEqual([text]);
    expect(text).not.toMatch(/null|undefined|1970/);
  });

  test("all of them are tested here", () => {
    expect(openapi.components.schemas.Freshness.properties.reasons.items.enum.toSorted()).toEqual([
      "missing_results",
      "no_known_results",
      "no_recent_import",
    ]);
  });

  test("shows the day without an hour, because the hour may not be real", async () => {
    await show(inventedLeague("Old League", { ...missing(1), latest_result_at: "2030-02-20T00:00:00Z" }));

    expect(lines()[0]).toContain("20 Feb 2030.");
    expect(lines()[0]).not.toContain("00:00");
  });
});

describe("only the backend decides", () => {
  test("old dates and numbers alone do not make a warning", async () => {
    const { container } = await show(
      inventedLeague("Odd League", {
        status: "current",
        latest_result_at: "2001-01-01T15:00:00Z",
        missing_results: 9,
      }),
    );
    expect(container.textContent).toBe("");
  });

  test("a recent result does not remove the warning", async () => {
    const now = new Date().toISOString();
    await show(inventedLeague("Odd League", { ...missing(0), latest_result_at: now }));

    expect(lines()[0]).toContain("0 results are overdue or in conflict.");
  });
});

describe("no warning", () => {
  test("nothing is said, and no empty region is announced, when all leagues are up to date", async () => {
    const { container } = await show(inventedLeague("One"), inventedLeague("Two"));

    expect(container.textContent).toBe("");
    expect(screen.queryByRole("region")).toBeNull();
  });

  test("no league at all is not the same as data that is up to date", async () => {
    await show();

    expect(screen.getByRole("region").textContent).toBe("There is no football data yet.");
    expect(screen.queryByText(/Warning/)).toBeNull();
  });
});

describe("the request", () => {
  afterEach(() => void vi.useRealTimers());

  test("nothing is claimed before the answer arrives", () => {
    simulateFetch(noAnswerYet);
    render(<Banner />);

    expect(screen.getByRole("region").textContent).toBe("Checking whether the data is up to date…");
  });

  test.each([
    ["the backend is stopped", async () => new Response(null, { status: 502 }), "not reachable"],
    ["the backend fails", async () => new Response(null, { status: 503 }), "HTTP 503"],
    ["the answer is unexpected", async () => Response.json([{}]), "not in the expected form"],
  ])("the banner stays and says so when %s", async (_name, answer, reason) => {
    simulateFetch(answer);
    render(<Banner />);

    expect((await screen.findByRole("alert")).textContent).toContain(reason);
    expect(screen.getByText("Could not check whether the data is up to date.")).toBeTruthy();
    expect(screen.queryByText(/Warning/)).toBeNull();
  });

  test("a timeout can be repeated, and the new answer replaces the error", async () => {
    vi.useFakeTimers();
    simulateFetch(noAnswerYet);
    render(<Banner />);
    await act(() => vi.advanceTimersByTimeAsync(15_000));
    expect(screen.getByRole("alert").textContent).toContain("within 15 seconds");

    const fetch = simulateBackend([inventedLeague("Old League", missing(2))]);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("region").textContent).toBe("Checking whether the data is up to date…");
    await act(() => vi.advanceTimersByTimeAsync(0));

    expect(lines()[0]).toContain("2 results are overdue");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(/Could not check/)).toBeNull();
    expect(fetch).toHaveBeenCalledOnce();
  });

  test("the keyboard is not lost when the new answer needs no warning", async () => {
    simulateFetch(async () => new Response(null, { status: 502 }));
    const { container } = render(<Banner />);
    const button = await screen.findByRole("button", { name: "Try again" });
    simulateBackend();
    button.focus();
    fireEvent.click(button);
    await vi.waitFor(() => expect(container.textContent).toBe(""));

    expect(container.contains(document.activeElement)).toBe(true);
  });
});
