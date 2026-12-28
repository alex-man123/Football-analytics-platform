import type { ApiData, ApiProblem } from "./api/client";
import { useApi, type RequestState } from "./api/useApi";

function StatusRow({ label, value, healthy }: { label: string; value: string; healthy: boolean }) {
  return (
    <div className="flex items-center justify-between py-3">
      <dt className="text-slate-600">{label}</dt>
      <dd className={healthy ? "font-medium text-emerald-700" : "font-medium text-red-700"}>{value}</dd>
    </div>
  );
}

function problemText(problem: ApiProblem): string {
  switch (problem.kind) {
    case "unreachable":
      return "The backend is not reachable. Check that it is running on port 8000.";
    case "http":
      return `The backend answered with an error (HTTP ${problem.status}).`;
    case "invalid":
      return "The answer is not in the expected form, so the status is not known.";
  }
}

function HealthStatus({ state }: { state: RequestState<ApiData<"/api/v1/health">> }) {
  if (state.kind === "loading") {
    return <p role="status" className="py-3 text-slate-600">Checking the backend…</p>;
  }
  if (state.kind === "failed") {
    return <p role="alert" className="py-3 text-red-700">{problemText(state.problem)}</p>;
  }
  const databaseOk = state.data.database === "ok";
  return (
    <dl className="divide-y divide-slate-200">
      <StatusRow label="API" value="Running" healthy />
      <StatusRow label="Database" value={databaseOk ? "Connected" : "Unavailable"} healthy={databaseOk} />
    </dl>
  );
}

export default function App() {
  const state = useApi("/api/v1/health", {});

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-12 text-slate-900">
      <main className="mx-auto max-w-md">
        <h1 className="text-2xl font-semibold">AI Sports Predictor</h1>
        <section className="mt-6 rounded-lg border border-slate-200 bg-white px-5 py-4">
          <h2 className="font-medium">System status</h2>
          <HealthStatus state={state} />
        </section>
      </main>
    </div>
  );
}
