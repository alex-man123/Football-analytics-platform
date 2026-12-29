/** The only place that sends requests to the API. All types come from the API contract. */
import { dataSchema, ERROR_SCHEMA, findMismatch } from "./contract";
import type { components, paths } from "./schema";

export type ErrorResponse = components["schemas"]["ErrorResponse"];

/** Addresses that can be read. */
export type ApiPath = {
  [P in keyof paths]: paths[P] extends { get: object } ? P : never;
}[keyof paths];

type Operation<P extends ApiPath> = paths[P]["get"];

type Body<R> = R extends { content: { "application/json": infer B } } ? B : never;
type Bodies<R> = { [Status in keyof R]: Body<R[Status]> }[keyof R];

/** What the address returns, without the form of the errors. */
export type ApiData<P extends ApiPath> = Exclude<Bodies<Operation<P>["responses"]>, ErrorResponse>;

/** Parameters in the address, such as the ID of a match, and filters after "?". */
export type ApiParameters<P extends ApiPath> = Pick<Operation<P>["parameters"], "path" | "query">;

export type ApiProblem =
  /** No answer: the network fails, or the API is stopped. */
  | { kind: "unreachable" }
  /** The connection works, but the answer is not complete in time. */
  | { kind: "timeout" }
  /** The backend answered with an error. `error` is null when it is not in the usual form. */
  | { kind: "http"; status: number; error: ErrorResponse["error"] | null }
  /** The answer looks successful, but its content is not what the contract promises. */
  | { kind: "invalid"; place: string };

export type ApiResult<T> =
  | { kind: "data"; data: T }
  | { kind: "problem"; problem: ApiProblem }
  | { kind: "cancelled" };

// Longer than the 3 seconds after which the backend itself gives up on a stopped database.
export const TIMEOUT_SECONDS = 15;

// Sent by a proxy, such as Vite, when the server behind it does not answer.
const GATEWAY_STATUSES = [502, 504];

/** Never throws for a failed request, so a problem cannot be forgotten by the caller. */
export async function apiGet<P extends ApiPath>(
  path: P,
  parameters: ApiParameters<P>,
  signal: AbortSignal,
): Promise<ApiResult<ApiData<P>>> {
  const url = buildUrl(path, parameters);
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), TIMEOUT_SECONDS * 1000);
  let response: Response;
  let body: unknown;
  try {
    response = await fetch(url, { signal: AbortSignal.any([signal, timeout.signal]) });
    // Still inside the time limit: a server can also stop in the middle of an answer.
    body = parseJson(await response.text());
  } catch {
    if (signal.aborted) return { kind: "cancelled" };
    const kind = timeout.signal.aborted ? "timeout" : "unreachable";
    return { kind: "problem", problem: { kind } };
  } finally {
    clearTimeout(timer);
  }

  const schema = dataSchema(path, response.status);
  const mismatch = schema ? findMismatch(body, schema) : "status";
  // The only cast: the line above has just checked it.
  if (mismatch === null) return { kind: "data", data: body as ApiData<P> };
  if (response.ok) return { kind: "problem", problem: { kind: "invalid", place: mismatch } };
  return { kind: "problem", problem: describeError(response.status, body) };
}

function describeError(status: number, body: unknown): ApiProblem {
  if (findMismatch(body, ERROR_SCHEMA) === null) {
    return { kind: "http", status, error: (body as ErrorResponse).error };
  }
  if (GATEWAY_STATUSES.includes(status)) return { kind: "unreachable" };
  return { kind: "http", status, error: null };
}

/** Undefined, which is never valid JSON, for an empty body or one that is not JSON. */
function parseJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export function buildUrl<P extends ApiPath>(path: P, parameters: ApiParameters<P>): string {
  const inPath = (parameters.path ?? {}) as Record<string, string | number>;
  const url = path.replace(/\{(\w+)\}/g, (_, name: string) => encodeURIComponent(inPath[name]!));

  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(parameters.query ?? {})) {
    // An empty filter is not sent: the API would search for the text "null".
    if (value !== undefined && value !== null) query.set(name, String(value));
  }
  return query.size ? `${url}?${query}` : url;
}
