import { useEffect, useState } from "react";

import {
  apiGet,
  buildUrl,
  type ApiData,
  type ApiParameters,
  type ApiPath,
  type ApiProblem,
} from "./client";

export type RequestState<T> =
  | { kind: "loading" }
  | { kind: "loaded"; data: T }
  /** `retry` sends the same request again. Only a failed request can be repeated. */
  | { kind: "failed"; problem: ApiProblem; retry: () => void };

const LOADING = { kind: "loading" } as const;

/** Reads an address of the API, and reads again when the address or its parameters change. */
export function useApi<P extends ApiPath>(
  path: P,
  parameters: ApiParameters<P>,
): RequestState<ApiData<P>> {
  const url = buildUrl(path, parameters);
  const [attempt, setAttempt] = useState(1);
  const [answer, setAnswer] = useState<{ request: string; state: RequestState<ApiData<P>> }>();
  const request = `${attempt} ${url}`;

  useEffect(() => {
    const controller = new AbortController();
    void apiGet(path, parameters, controller.signal).then((result) => {
      // Nobody waits for this answer any more, even if it arrived.
      if (controller.signal.aborted || result.kind === "cancelled") return;
      const state: RequestState<ApiData<P>> =
        result.kind === "data"
          ? { kind: "loaded", data: result.data }
          : {
              kind: "failed",
              problem: result.problem,
              // Not "one more": two quick clicks must send a single request.
              retry: () => setAttempt(attempt + 1),
            };
      setAnswer({ request, state });
    });
    return () => {
      controller.abort();
      // Returning to earlier parameters reads them again, and does not show the old answer.
      setAnswer(undefined);
    };
    // The request contains the path and the parameters, which are a new object at every render.
  }, [request]);

  // The answer of another request must not appear under this one, not even briefly.
  return answer?.request === request ? answer.state : LOADING;
}
