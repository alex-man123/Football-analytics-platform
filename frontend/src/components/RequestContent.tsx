import { useRef, type ReactNode } from "react";

import type { RequestState } from "../api/useApi";
import { ErrorState } from "./ErrorState";
import { LoadingState } from "./LoadingState";

interface Props<T> {
  state: RequestState<T>;
  loadingText?: string;
  children: (data: T) => ReactNode;
}

/** Shows a request in one section of a page. A failure stays inside its section. */
export function RequestContent<T>({ state, loadingText, children }: Props<T>) {
  const section = useRef<HTMLDivElement>(null);

  function content(): ReactNode {
    switch (state.kind) {
      case "loading":
        return <LoadingState>{loadingText}</LoadingState>;
      case "failed": {
        const retry = () => {
          // The button disappears. Without this, the keyboard returns to the top of the page.
          section.current?.focus();
          state.retry();
        };
        return <ErrorState problem={state.problem} onRetry={retry} />;
      }
      case "loaded":
        return children(state.data);
    }
  }
  return <div ref={section} tabIndex={-1}>{content()}</div>;
}
