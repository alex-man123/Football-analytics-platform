import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, test, vi } from "vitest";

import type { ApiProblem } from "../api/client";
import type { RequestState } from "../api/useApi";
import { EmptyState } from "./EmptyState";
import { RequestContent } from "./RequestContent";

function show(state: RequestState<string[]>, loadingText?: string) {
  return (
    <RequestContent state={state} loadingText={loadingText}>
      {(items) => (items.length ? <p>{items.join()}</p> : <EmptyState>No teams found.</EmptyState>)}
    </RequestContent>
  );
}
const failed = (problem: ApiProblem, retry = vi.fn()): RequestState<string[]> => ({
  kind: "failed",
  problem,
  retry,
});

describe("one state at a time", () => {
  test("loading, with its own text or the usual one", () => {
    const { rerender } = render(show({ kind: "loading" }));
    expect(screen.getByRole("status").textContent).toBe("Loading…");
    rerender(show({ kind: "loading" }, "Reading the teams…"));
    expect(screen.getByRole("status").textContent).toBe("Reading the teams…");
    expect(screen.queryByRole("button")).toBeNull();
  });

  test("the data", () => {
    render(show({ kind: "loaded", data: ["Invented FC"] }));
    expect(screen.getByText("Invented FC")).toBeTruthy();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("no data is neither an error nor loading", () => {
    render(show({ kind: "loaded", data: [] }));
    expect(screen.getByText("No teams found.")).toBeTruthy();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("a failure", () => {
  const error = { code: "match_not_found", message: "Match 42 does not exist.", details: [] };

  test.each<[ApiProblem, string]>([
    [{ kind: "timeout" }, "The backend did not answer within 15 seconds."],
    [
      { kind: "unreachable" },
      "The backend is not reachable. Check that it is running on port 8000.",
    ],
    [
      { kind: "http", status: 404, error },
      "The backend answered with an error (HTTP 404): Match 42 does not exist.",
    ],
    [
      { kind: "http", status: 500, error: null },
      "The backend answered with an error (HTTP 500).",
    ],
    [
      { kind: "invalid", place: "answer.x" },
      "The answer of the backend is not in the expected form, so it is not shown.",
    ],
  ])("%j has its own text", (problem, text) => {
    render(show(failed(problem)));

    expect(screen.getByRole("alert").textContent).toBe(text);
    expect(screen.queryByRole("status")).toBeNull();
  });

  test("the button can be used from the keyboard and names its error", () => {
    const retry = vi.fn();
    render(show(failed({ kind: "timeout" }, retry)));
    const button = screen.getByRole("button", { name: "Try again" });

    expect(button.tagName).toBe("BUTTON");
    expect(button.getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id);
    fireEvent.click(button);
    expect(retry).toHaveBeenCalledOnce();
  });

  test("the keyboard stays in the section when the button disappears", () => {
    const { rerender } = render(show(failed({ kind: "timeout" })));
    const button = screen.getByRole("button");
    button.focus();
    fireEvent.click(button);
    rerender(show({ kind: "loading" }));

    expect(document.activeElement).toBe(screen.getByRole("status").parentElement);
  });

  test("does not hide the other sections of the page", () => {
    render(
      <>
        {show(failed({ kind: "timeout" }))}
        {show({ kind: "loaded", data: ["Invented FC"] })}
      </>,
    );
    expect(screen.getByRole("alert")).toBeTruthy();
    expect(screen.getByText("Invented FC")).toBeTruthy();
  });
});
