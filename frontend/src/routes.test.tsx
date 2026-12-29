import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { StrictMode } from "react";
import { createMemoryRouter, type RouteObject } from "react-router";
import { RouterProvider } from "react-router/dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

import { routes } from "./routes";
import { inventedLeague, READ_AT_START, simulateBackend, simulateFetch } from "./test/fetch";

let fetch: ReturnType<typeof simulateFetch>;

beforeEach(() => {
  // jsdom does not scroll.
  vi.stubGlobal("scrollTo", vi.fn());
  fetch = simulateBackend();
  document.title = "";
});

/** Opens the application at an address, as if it was typed in the browser. */
async function open(address: string, shown: RouteObject[] = routes) {
  const router = createMemoryRouter(shown, { initialEntries: [address] });
  const page = render(<RouterProvider router={router} />);
  await screen.findByText("Connected");
  return { router, ...page };
}

const heading = () => screen.getByRole("heading", { level: 1 });
const menu = () => within(screen.getByRole("navigation", { name: "Main" }));
const requests = () => fetch.mock.calls.map(([url]) => url);
/** Without the requests of the pages. */
const startRequests = () => requests().filter((url) => READ_AT_START.includes(url));

async function click(link: HTMLElement) {
  await act(async () => void fireEvent.click(link));
}

const PAGES = [
  ["/", "Dashboard"],
  ["/fixtures", "Fixtures"],
  ["/predictions", "Predictions"],
  ["/matches/7", "Match Analysis"],
  ["/matches/2147483647", "Match Analysis"],
] as const;

const NOT_READY = PAGES.filter(([address]) => address === "/" || address === "/predictions");

const MISSING = [
  "/nothing",
  "/fixtures/7",
  "/matches",
  "/matches/7/more",
  "/matches/abc",
  "/matches/0",
  "/matches/-1",
  "/matches/1.5",
  "/matches/1e3",
  "/matches/007",
  "/matches/%207",
  "/matches/2147483648",
  "/matches/99999999999999999999",
];

describe("an address opened directly", () => {
  test.each(PAGES)("%s shows the page %s", async (address, title) => {
    await open(address);

    expect(heading().textContent).toBe(title);
    expect(document.title).toBe(`${title} — AI Sports Predictor`);
    expect(screen.getAllByRole("main")).toHaveLength(1);
  });

  test.each(NOT_READY)("%s is not ready, so it shows no number and reads nothing", async (address) => {
    await open(address);

    const text = screen.getByRole("main").textContent;
    expect(text).toContain("This page is not ready yet.");
    expect(text).not.toMatch(/[0-9]/);
    expect(requests()).toEqual(READ_AT_START);
  });

  test.each(MISSING)("%s is not found and reads nothing", async (address) => {
    await open(address);

    expect(heading().textContent).toBe("Page not found");
    expect(document.title).toBe("Page not found — AI Sports Predictor");
    expect(requests()).toEqual(READ_AT_START);
  });

  test("does not take the focus, like any other web page", async () => {
    await open("/fixtures");
    expect(document.activeElement).toBe(document.body);
  });
});

describe("navigation", () => {
  test("the menu has the three pages of this version, and nothing else", async () => {
    await open("/");
    const links = menu().getAllByRole("link");

    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["Dashboard", "/"],
      ["Fixtures", "/fixtures"],
      ["Predictions", "/predictions"],
    ]);
  });

  test("every link opens its page and becomes the only active one", async () => {
    await open("/matches/7");
    expect(menu().queryByRole("link", { current: "page" })).toBeNull();

    for (const title of ["Fixtures", "Predictions", "Dashboard"]) {
      await click(menu().getByRole("link", { name: title }));

      expect(heading().textContent).toBe(title);
      expect(document.title).toBe(`${title} — AI Sports Predictor`);
      const active = menu().getAllByRole("link", { current: "page" });
      expect(active.map((link) => link.textContent)).toEqual([title]);
    }
  });

  test("the active page is marked by more than a colour", async () => {
    await open("/fixtures");
    const line = (name: string) => menu().getByRole("link", { name }).className;

    expect(line("Fixtures")).toContain("border-slate-900");
    expect(line("Dashboard")).toContain("border-transparent");
  });

  test("the name of the application and a missing page lead to the Dashboard", async () => {
    const { router } = await open("/nothing");
    await click(screen.getByRole("link", { name: "Go to the Dashboard" }));
    expect(heading().textContent).toBe("Dashboard");

    await act(() => router.navigate("/fixtures"));
    await click(screen.getByRole("link", { name: "AI Sports Predictor" }));
    expect(heading().textContent).toBe("Dashboard");
  });

  test("back and forward show the right page, title and focus", async () => {
    const { router } = await open("/");
    await click(menu().getByRole("link", { name: "Fixtures" }));
    await click(menu().getByRole("link", { name: "Predictions" }));

    for (const [step, title] of [[-1, "Fixtures"], [-1, "Dashboard"], [1, "Fixtures"]] as const) {
      await act(() => router.navigate(step));
      expect(heading().textContent).toBe(title);
      expect(document.title).toBe(`${title} — AI Sports Predictor`);
      expect(document.activeElement).toBe(heading());
    }
  });
});

describe("the keyboard", () => {
  test("goes to the heading of the new page", async () => {
    await open("/");
    await click(menu().getByRole("link", { name: "Fixtures" }));

    expect(document.activeElement).toBe(heading());
    expect(heading().textContent).toBe("Fixtures");
  });

  test("goes to the heading also between two matches", async () => {
    const { router } = await open("/matches/7");
    await act(() => router.navigate("/matches/8"));

    expect(document.activeElement).toBe(heading());
  });

  test("stays in place when only a filter changes in the address", async () => {
    const { router } = await open("/fixtures");
    const link = menu().getByRole("link", { name: "Predictions" });
    link.focus();
    await act(() => router.navigate("/fixtures?league=invented"));

    expect(document.activeElement).toBe(link);
  });

  test("can skip the menu, without changing the address", async () => {
    const { router } = await open("/fixtures");
    const skip = screen.getByRole("link", { name: "Skip to content" });

    // The first element that Tab reaches.
    expect(document.querySelector("a, button, [tabindex='0']")).toBe(skip);
    // False when the browser is told not to follow the link to "#content".
    expect(fireEvent.click(skip)).toBe(false);
    expect(document.activeElement).toBe(screen.getByRole("main"));
    expect(router.state.location).toMatchObject({ pathname: "/fixtures", hash: "" });
  });
});

describe("the status of the system", () => {
  test("is in the footer of every page and is read once, not at each navigation", async () => {
    const { router } = await open("/");
    for (const [address] of [...PAGES, ["/nothing"], ["/"]]) {
      await act(() => router.navigate(address));
      const footer = within(screen.getByRole("contentinfo"));
      expect(footer.getByRole("heading", { name: "System status" })).toBeTruthy();
      expect(footer.getByText("Connected")).toBeTruthy();
    }

    expect(startRequests()).toEqual(READ_AT_START);
  });

  test("does not hide the page when it cannot be read", async () => {
    simulateFetch(() => Promise.reject(new TypeError("Failed to fetch")));
    const router = createMemoryRouter(routes, { initialEntries: ["/fixtures"] });
    render(<RouterProvider router={router} />, { wrapper: StrictMode });

    const footer = within(screen.getByRole("contentinfo"));
    expect((await footer.findByRole("alert")).textContent).toContain("not reachable");
    expect(footer.getByRole("button", { name: "Try again" })).toBeTruthy();
    expect(heading().textContent).toBe("Fixtures");
  });
});

describe("the warning about old data", () => {
  const old = inventedLeague("Old League", {
    status: "outdated",
    reasons: ["missing_results"],
    missing_results: 3,
  });

  test("is on every page, outside its content, and is read once", async () => {
    fetch = simulateBackend([old]);
    const { router } = await open("/");
    for (const [address] of [...PAGES, ["/nothing"], ["/"]]) {
      await act(() => router.navigate(address));
      const banner = screen.getByRole("region", { name: "Data freshness" });
      expect(banner.textContent).toContain("3 results are overdue");
      expect(screen.getByRole("main").contains(banner)).toBe(false);
    }
    await act(() => router.navigate(-1));

    expect(startRequests()).toEqual(READ_AT_START);
  });

  test("does not block the menu, the page or the status when it cannot be read", async () => {
    simulateFetch(async (_signal, url) =>
      url === "/api/v1/health"
        ? Response.json({ status: "ok", database: "ok" })
        : new Response(null, { status: 500 }),
    );
    await open("/");
    const banner = within(screen.getByRole("region", { name: "Data freshness" }));
    expect(await banner.findByRole("alert")).toBeTruthy();
    await click(menu().getByRole("link", { name: "Predictions" }));

    expect(heading().textContent).toBe("Predictions");
    expect(screen.getByText("This page is not ready yet.")).toBeTruthy();
    expect(screen.getByText("Connected")).toBeTruthy();
    // The error stays visible on the next page too.
    expect(banner.getByRole("alert")).toBeTruthy();
  });
});

test("a page that stops with an error keeps the menu, and the others still work", async () => {
  // React and the router report the error in the console, as they should.
  const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
  function Broken(): never {
    throw new Error("internal detail");
  }
  // The real routes, with one page replaced.
  const [layout] = routes;
  const [group] = layout!.children!;
  const pages = group!.children!.map((page) =>
    page.path === "/predictions" ? { path: page.path, element: <Broken /> } : page,
  );
  await open("/", [
    { element: layout!.element, children: [{ errorElement: group!.errorElement, children: pages }] },
  ]);
  await click(menu().getByRole("link", { name: "Predictions" }));

  expect(heading().textContent).toBe("Something went wrong");
  expect(within(screen.getByRole("main")).getByRole("alert")).toBeTruthy();
  expect(document.body.textContent).not.toContain("internal detail");
  expect(screen.getByText("Connected")).toBeTruthy();

  await click(menu().getByRole("link", { name: "Fixtures" }));
  expect(heading().textContent).toBe("Fixtures");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(startRequests()).toEqual(READ_AT_START);
  consoleError.mockRestore();
});
