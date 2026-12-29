import { useEffect, type ReactNode } from "react";

/** One page: its heading, and the same title in the browser tab. */
export function Page({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} — AI Sports Predictor`;
  }, [title]);

  return (
    <>
      {/* tabIndex lets the layout move the focus here when the page changes. */}
      <h1 tabIndex={-1} className="text-2xl font-semibold">{title}</h1>
      <div className="mt-6">{children}</div>
    </>
  );
}
