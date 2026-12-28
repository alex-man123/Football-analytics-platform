import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";

import { noAnswerYet, simulateFetch } from "../test/fetch";
import type { components } from "./schema";
import { useApi, type RequestState } from "./useApi";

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
      expect(result.current).toMatchObject({ kind: "failed", problem: { kind: "unreachable" } }),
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

  test("returning to earlier parameters reads them again", async () => {
    const { fetch, answer } = answersOnDemand();
    const { result, rerender } = renderHook(useSeasons, { initialProps: { league: "a" } });
    await answer("a");
    rerender({ league: "b" });
    rerender({ league: "a" });

    expect(result.current).toEqual({ kind: "loading" });
    expect(fetch).toHaveBeenCalledTimes(3);
    await answer("a");
    expect(result.current).toEqual({ kind: "loaded", data: [season("a")] });
  });

  test("two requests at the same time do not disturb each other", async () => {
    const { answer } = answersOnDemand();
    const first = renderHook(useSeasons, { initialProps: { league: "a" } });
    const second = renderHook(useSeasons, { initialProps: { league: "b" } });
    await answer("b");

    expect(first.result.current).toEqual({ kind: "loading" });
    expect(second.result.current).toEqual({ kind: "loaded", data: [season("b")] });
    first.unmount();
    expect(second.result.current).toEqual({ kind: "loaded", data: [season("b")] });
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

describe("retry", () => {
  afterEach(() => void vi.useRealTimers());

  function retry(state: RequestState<unknown>) {
    if (state.kind !== "failed") throw new Error(`Nothing to repeat: ${state.kind}`);
    act(state.retry);
  }

  /** Each request gets the next answer. The last one stays without an answer. */
  function answersInOrder(...answers: ((signal: AbortSignal) => Promise<Response>)[]) {
    return simulateFetch((signal) => (answers.shift() ?? noAnswerYet)(signal));
  }
  const failure = async () => new Response(null, { status: 500 });
  const success = async () => Response.json([season("a")]);

  test("after a timeout, reads again and has 15 new seconds", async () => {
    vi.useFakeTimers();
    answersInOrder(noAnswerYet, noAnswerYet);
    const { result } = renderHook(useSeasons, { initialProps: { league: "a" } });

    await act(() => vi.advanceTimersByTimeAsync(15_000));
    expect(result.current).toMatchObject({ kind: "failed", problem: { kind: "timeout" } });
    retry(result.current);
    expect(result.current).toEqual({ kind: "loading" });
    await act(() => vi.advanceTimersByTimeAsync(14_999));
    expect(result.current).toEqual({ kind: "loading" });
    await act(() => vi.advanceTimersByTimeAsync(1));
    expect(result.current).toMatchObject({ kind: "failed", problem: { kind: "timeout" } });
  });

  test("after an HTTP error, sends the same address and shows the new data", async () => {
    const fetch = answersInOrder(failure, success);
    const { result } = renderHook(useSeasons, { initialProps: { league: "a" } });
    await waitFor(() =>
      expect(result.current).toMatchObject({ problem: { kind: "http", status: 500 } }),
    );
    retry(result.current);

    expect(result.current).toEqual({ kind: "loading" });
    await waitFor(() => expect(result.current).toEqual({ kind: "loaded", data: [season("a")] }));
    expect(fetch.mock.calls.map(([url]) => url)).toEqual([
      "/api/v1/seasons?league=a",
      "/api/v1/seasons?league=a",
    ]);
  });

  test("uses the present parameters, not the first ones", async () => {
    const fetch = answersInOrder(failure, failure, success);
    const { result, rerender } = renderHook(useSeasons, { initialProps: { league: "a" } });
    await waitFor(() => expect(result.current.kind).toBe("failed"));
    rerender({ league: "b" });
    await waitFor(() => expect(result.current.kind).toBe("failed"));
    retry(result.current);

    expect(fetch.mock.calls.at(-1)?.[0]).toBe("/api/v1/seasons?league=b");
  });

  test("never shows the old error while it reads again", async () => {
    answersInOrder(failure);
    const seen: string[] = [];
    const { result } = renderHook(() => {
      const state = useSeasons({ league: "a" });
      seen.push(state.kind);
      return state;
    });
    await waitFor(() => expect(result.current.kind).toBe("failed"));
    seen.length = 0;
    retry(result.current);

    expect(new Set(seen)).toEqual(new Set(["loading"]));
  });

  test("two quick clicks send one request", async () => {
    const fetch = answersInOrder(failure);
    const { result } = renderHook(useSeasons, { initialProps: { league: "a" } });
    await waitFor(() => expect(result.current.kind).toBe("failed"));
    const failed = result.current;
    retry(failed);
    retry(failed);

    expect(fetch).toHaveBeenCalledTimes(2);
    expect(fetch.mock.calls[1]?.[1].signal.aborted).toBe(false);
  });

  test("can be used more than once", async () => {
    const fetch = answersInOrder(failure, failure, success);
    const { result } = renderHook(useSeasons, { initialProps: { league: "a" } });
    for (const requests of [1, 2]) {
      await waitFor(() => expect(result.current.kind).toBe("failed"));
      expect(fetch).toHaveBeenCalledTimes(requests);
      retry(result.current);
    }
    await waitFor(() => expect(result.current.kind).toBe("loaded"));
  });
});
