import type { ReactNode } from "react";

export function LoadingState({ children = "Loading…" }: { children?: ReactNode }) {
  return <p role="status" className="py-3 text-slate-600">{children}</p>;
}
