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
  | { kind: "failed"; problem: ApiProblem };

const LOADING = { kind: "loading" } as const;

/** Reads an address of the API, and reads again when the address or its parameters change. */
export function useApi<P extends ApiPath>(
  path: P,
  parameters: ApiParameters<P>,
): RequestState<ApiData<P>> {
  const url = buildUrl(path, parameters);
  const [answer, setAnswer] = useState<{ url: string; state: RequestState<ApiData<P>> }>();

  useEffect(() => {
    const controller = new AbortController();
    void apiGet(path, parameters, controller.signal).then((result) => {
      // Nobody waits for this answer any more, even if it arrived.
      if (controller.signal.aborted || result.kind === "cancelled") return;
      const state: RequestState<ApiData<P>> =
        result.kind === "data"
          ? { kind: "loaded", data: result.data }
          : { kind: "failed", problem: result.problem };
      setAnswer({ url, state });
    });
    return () => controller.abort();
    // The address contains the path and the parameters, which are a new object at every render.
  }, [url]);

  // An answer for other parameters must not appear under the new ones, not even briefly.
  return answer?.url === url ? answer.state : LOADING;
}
