import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, test } from "vitest";

import { noAnswerYet, simulateFetch } from "../test/fetch";
import type { components } from "./schema";
import { useApi } from "./useApi";

function season(league: string): components["schemas"]["SeasonItem"] {
  return {
    league,
    label: "2030/31",
    start_year: 2030,
    start_date: "2030-08-01",
    end_date: "2031-05-31",
    is_current: true,
  };
}

const useSeasons = ({ league }: { league: string }) =>
  useApi("/api/v1/seasons", { query: { league } });

/** Answers only when the test decides, even after the request was cancelled. */
function answersOnDemand() {
  const answers = new Map<string, (response: Response) => void>();
  const fetch = simulateFetch(
    (_signal, url) => new Promise((resolve) => answers.set(url.split("=")[1]!, resolve)),
  );
  const answer = (league: string) =>
    act(async () => answers.get(league)!(Response.json([season(league)])));
  return { fetch, answer };
}

describe("useApi", () => {
  test("goes from loading to loaded", async () => {
    const { answer } = answersOnDemand();
    const { result } = renderHook(useSeasons, { initialProps: { league: "a" } });

    expect(result.current).toEqual({ kind: "loading" });
    await answer("a");
    expect(result.current).toEqual({ kind: "loaded", data: [season("a")] });
  });

  test("goes from loading to failed, with the reason", async () => {
    simulateFetch(() => Promise.reject(new TypeError("Failed to fetch")));
    const { result } = renderHook(useSeasons, { initialProps: { league: "a" } });

    await waitFor(() =>
      expect(result.current).toEqual({ kind: "failed", problem: { kind: "unreachable" } }),
    );
  });

  test("never shows the old data under the new parameters", async () => {
    const { answer } = answersOnDemand();
    const seen: string[] = [];
    const { rerender } = renderHook(
      (props: { league: string }) => {
        const state = useSeasons(props);
        seen.push(`${props.league}: ${state.kind === "loaded" ? state.data[0]?.league : state.kind}`);
      },
      { initialProps: { league: "a" } },
    );
    await answer("a");
    rerender({ league: "b" });
    await answer("b");

    expect([...new Set(seen)]).toEqual(["a: loading", "a: a", "b: loading", "b: b"]);
  });

  test("an old answer that arrives late does not replace the new one", async () => {
    const { fetch, answer } = answersOnDemand();
    const { result, rerender } = renderHook(useSeasons, { initialProps: { league: "a" } });
    rerender({ league: "b" });
    await answer("b");
    await answer("a");

    expect(result.current).toEqual({ kind: "loaded", data: [season("b")] });
    expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(true);
    expect(fetch.mock.calls[1]?.[1].signal.aborted).toBe(false);
  });

  test("the same parameters do not send another request", async () => {
    const { fetch, answer } = answersOnDemand();
    const { rerender } = renderHook(useSeasons, { initialProps: { league: "a" } });
    await answer("a");
    rerender({ league: "a" });

    expect(fetch).toHaveBeenCalledTimes(1);
  });

  test("the request is cancelled when the component disappears", () => {
    const fetch = simulateFetch(noAnswerYet);
    const { unmount } = renderHook(useSeasons, { initialProps: { league: "a" } });
    unmount();

    expect(fetch.mock.calls[0]?.[1].signal.aborted).toBe(true);
  });
});
