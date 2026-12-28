import type { ReactNode } from "react";

/** For a correct answer without data. The text says what is missing and why, if it is known. */
export function EmptyState({ children }: { children: ReactNode }) {
  return <p className="py-3 text-slate-600">{children}</p>;
}
