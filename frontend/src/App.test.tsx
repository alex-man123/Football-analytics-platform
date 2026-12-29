import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { simulateBackend } from "./test/fetch";

test("the application opens the page from the address of the browser", async () => {
  vi.stubGlobal("scrollTo", vi.fn());
  simulateBackend();
  window.history.replaceState(null, "", "/matches/7");
  // The router reads the address when the file is loaded.
  const { default: App } = await import("./App");
  render(<App />);

  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Match Analysis");
  expect(await screen.findByText("Connected")).toBeTruthy();
});
