import type { ApiData } from "../api/client";
import { useApi } from "../api/useApi";
import { RequestContent } from "./RequestContent";

function StatusRow({ label, value, healthy }: { label: string; value: string; healthy: boolean }) {
  return (
    <div className="flex items-center justify-between py-3">
      <dt className="text-slate-600">{label}</dt>
      <dd className={healthy ? "font-medium text-emerald-700" : "font-medium text-red-700"}>{value}</dd>
    </div>
  );
}

function HealthStatus({ health }: { health: ApiData<"/api/v1/health"> }) {
  const databaseOk = health.database === "ok";
  return (
    <dl className="divide-y divide-slate-200">
      <StatusRow label="API" value="Running" healthy />
      <StatusRow label="Database" value={databaseOk ? "Connected" : "Unavailable"} healthy={databaseOk} />
    </dl>
  );
}

export function SystemStatus() {
  const state = useApi("/api/v1/health", {});

  return (
    <section>
      <h2 className="font-medium">System status</h2>
      <RequestContent state={state} loadingText="Checking the backend…">
        {(health) => <HealthStatus health={health} />}
      </RequestContent>
    </section>
  );
}
