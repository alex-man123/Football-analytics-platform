import { useEffect, useState } from "react";

import { fetchHealth, type HealthResponse } from "./api/health";

type HealthState =
  | { kind: "loading" }
  | { kind: "error" }
  | { kind: "loaded"; health: HealthResponse };

function StatusRow({ label, value, healthy }: { label: string; value: string; healthy: boolean }) {
  return (
    <div className="flex items-center justify-between py-3">
      <dt className="text-slate-600">{label}</dt>
      <dd className={healthy ? "font-medium text-emerald-700" : "font-medium text-red-700"}>{value}</dd>
    </div>
  );
}

function HealthStatus({ state }: { state: HealthState }) {
  if (state.kind === "loading") {
    return <p role="status" className="py-3 text-slate-600">Checking the backend…</p>;
  }
  if (state.kind === "error") {
    return (
      <p role="alert" className="py-3 text-red-700">
        The backend is not reachable. Check that it is running on port 8000.
      </p>
    );
  }
  const databaseOk = state.health.database === "ok";
  return (
    <dl className="divide-y divide-slate-200">
      <StatusRow label="API" value="Running" healthy />
      <StatusRow label="Database" value={databaseOk ? "Connected" : "Unavailable"} healthy={databaseOk} />
    </dl>
  );
}

export default function App() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  useEffect(() => {
    // Cancel the request if the component is removed before the answer arrives.
    const controller = new AbortController();
    fetchHealth(controller.signal)
      .then((health) => setState({ kind: "loaded", health }))
      .catch(() => {
        if (!controller.signal.aborted) setState({ kind: "error" });
      });
    return () => controller.abort();
  }, []);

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
