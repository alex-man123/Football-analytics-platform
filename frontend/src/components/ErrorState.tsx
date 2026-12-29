import { useId } from "react";

import { TIMEOUT_SECONDS, type ApiProblem } from "../api/client";

function problemText(problem: ApiProblem): string {
  switch (problem.kind) {
    case "unreachable":
      return "The backend is not reachable. Check that it is running on port 8000.";
    case "timeout":
      return `The backend did not answer within ${TIMEOUT_SECONDS} seconds.`;
    case "http": {
      const reason = problem.error ? `: ${problem.error.message}` : ".";
      return `The backend answered with an error (HTTP ${problem.status})${reason}`;
    }
    case "invalid":
      return "The answer of the backend is not in the expected form, so it is not shown.";
  }
}

export function ErrorState({ problem, onRetry }: { problem: ApiProblem; onRetry: () => void }) {
  const textId = useId();
  return (
    <div className="py-3">
      <p id={textId} role="alert" className="text-red-700">{problemText(problem)}</p>
      <button
        type="button"
        // Says which error it belongs to when a page has more than one.
        aria-describedby={textId}
        onClick={onRetry}
        className="mt-3 rounded-md border border-slate-300 px-4 py-2 font-medium hover:bg-slate-100"
      >
        Try again
      </button>
    </div>
  );
}
