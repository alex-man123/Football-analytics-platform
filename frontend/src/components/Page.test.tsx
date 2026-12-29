import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";

import { Page } from "./Page";

test("the heading and the browser tab follow the title, also inside the same page", () => {
  const { rerender } = render(<Page title="First">text</Page>);
  expect(document.title).toBe("First — AI Sports Predictor");

  rerender(<Page title="Second">text</Page>);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Second");
  expect(document.title).toBe("Second — AI Sports Predictor");
});
