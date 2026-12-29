import { vi } from "vitest";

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
