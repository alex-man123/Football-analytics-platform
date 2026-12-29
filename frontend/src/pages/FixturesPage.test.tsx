import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

import openapi from "../../openapi.json";
import { MAX_PAGE, PAGE_SIZE, readPage } from "../components/Pagination";
import { routes } from "../routes";
import {
  inventedFixture,
  inventedLeague,
  noAnswerYet,
  simulateBackend,
  simulateFetch,
} from "../test/fetch";
import { readSeason } from "./FixturesPage";

const LEAGUES = [inventedLeague("First League"), inventedLeague("Second League")];
// 45 matches in the first league and 5 in the second one, all in 2030/31.
const FIXTURES = Array.from({ length: 50 }, (_, index) =>
  inventedFixture(index + 1, { league: index < 45 ? "first-league" : "second-league" }),
);

let fetch: ReturnType<typeof simulateFetch>;

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
  fetch = simulateBackend(LEAGUES, FIXTURES);
});

const settled = () =>
  vi.waitFor(() => expect(screen.queryByText(/^(Loading|Checking)/)).toBeNull());

async function open(address: string) {
  const router = createMemoryRouter(routes, { initialEntries: [address] });
  render(<RouterProvider router={router} />);
  await settled();
  return router;
}
const matches = () => within(screen.getByRole("region", { name: "Matches" }));
const rows = () => matches().getAllByRole("listitem");
const summary = () => matches().getByRole("status").textContent;
const filter = (label: string) => screen.getByLabelText<HTMLSelectElement>(label);
const shown = (label: string) => filter(label).selectedOptions[0]!.text;
const fixtureRequests = () =>
  fetch.mock.calls.map(([url]) => url).filter((url) => url.startsWith("/api/v1/fixtures"));

async function choose(label: string, text: string) {
  const option = [...filter(label).options].find((item) => item.text === text)!;
  fireEvent.change(filter(label), { target: { value: option.value } });
  await settled();
}
async function click(name: string) {
  await act(async () => void fireEvent.click(screen.getByRole("link", { name })));
  await settled();
}

describe("the list", () => {
  test("shows what the API returned, in the same order", async () => {
    fetch = simulateBackend(LEAGUES, [
      inventedFixture(7, {
        league: "second-league",
        kickoff_at: "2030-09-14T00:00:00Z",
        kickoff_confirmed: false,
        matchday: null,
      }),
      inventedFixture(3, { league: "first-league", matchday: 12 }),
    ]);
    await open("/fixtures");

    const texts = rows().map((row) => [...row.children].map((part) => part.textContent));
    expect(texts[0]).toEqual([
      // Never 00:00, which is not a real time, and no invented matchday.
      "14 Sept 2030 · Time to be confirmed",
      "Home 7 v Away 7",
      "Second League · 2030/31",
    ]);
    expect(texts[1]!.slice(1)).toEqual(["Home 3 v Away 3", "First League · 2030/31 · Matchday 12"]);
    expect(texts[1]![0]).toMatch(/^1[45] Sept 2030, [0-9]{2}:[0-9]{2}$/);
    expect(summary()).toBe("Matches 1 to 2 of 2");
  });

  test("leads from each match to its own analysis", async () => {
    const router = await open("/fixtures?league=second-league");
    const links = rows().map((row) => within(row).getByRole("link").getAttribute("href"));
    expect(links).toEqual(["/matches/46", "/matches/47", "/matches/48", "/matches/49", "/matches/50"]);

    await click("Home 47 v Away 47");
    expect(router.state.location.pathname).toBe("/matches/47");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Match Analysis");

    await act(() => router.navigate(-1));
    await settled();
    expect(shown("League")).toBe("Second League");
    expect(rows()).toHaveLength(5);
  });

  test("shows the code of a league until its name is known", async () => {
    simulateFetch(async (signal, url) =>
      url === "/api/v1/fixtures?limit=20&offset=0"
        ? Response.json({ items: FIXTURES.slice(0, 1), total: 1, limit: 20, offset: 0 })
        : noAnswerYet(signal),
    );
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/fixtures"] })} />);

    expect((await screen.findByRole("listitem")).textContent).toContain("first-league · 2030/31");
  });
});

describe("the filters", () => {
  test("offer the leagues and seasons of the API, each season once", async () => {
    await open("/fixtures");
    const texts = (label: string) => [...filter(label).options].map((option) => option.text);

    expect(texts("League")).toEqual(["All leagues", "First League", "Second League"]);
    expect(texts("Season")).toEqual(["All seasons", "2030/31", "2029/30"]);
    expect(fixtureRequests()).toEqual(["/api/v1/fixtures?limit=20&offset=0"]);
    // The leagues come from the only request that the application already makes.
    expect(fetch.mock.calls.filter(([url]) => url === "/api/v1/leagues")).toHaveLength(1);
  });

  test("are written in the address and sent to the API", async () => {
    const router = await open("/fixtures");
    await choose("League", "Second League");
    expect(router.state.location.search).toBe("?league=second-league");
    expect(summary()).toBe("Matches 1 to 5 of 5");

    await choose("Season", "2030/31");
    expect(router.state.location.search).toBe("?league=second-league&season=2030");
    expect(fixtureRequests().at(-1)).toBe(
      "/api/v1/fixtures?league=second-league&season=2030&limit=20&offset=0",
    );

    await choose("League", "All leagues");
    expect(router.state.location.search).toBe("?season=2030");
    expect(summary()).toBe("Matches 1 to 20 of 50");
  });

  test("are read from the address, as after a reload", async () => {
    await open("/fixtures?league=first-league&season=2030&page=3");

    expect([shown("League"), shown("Season")]).toEqual(["First League", "2030/31"]);
    expect(summary()).toBe("Matches 41 to 45 of 45");
    // One request, already with the filters.
    expect(fixtureRequests()).toEqual([
      "/api/v1/fixtures?league=first-league&season=2030&limit=20&offset=40",
    ]);
  });

  test("follow back and forward", async () => {
    const router = await open("/fixtures");
    await choose("League", "Second League");
    await choose("League", "First League");
    await click("Next");

    const states: string[][] = [];
    for (const step of [-1, -1, -1, 1, 1, 1]) {
      await act(() => router.navigate(step));
      await settled();
      states.push([shown("League"), summary()!]);
    }
    expect(states).toEqual([
      ["First League", "Matches 1 to 20 of 45"],
      ["Second League", "Matches 1 to 5 of 5"],
      ["All leagues", "Matches 1 to 20 of 50"],
      ["Second League", "Matches 1 to 5 of 5"],
      ["First League", "Matches 1 to 20 of 45"],
      ["First League", "Matches 21 to 40 of 45"],
    ]);
  });

  test("return to the first page and keep the keyboard and the scroll position", async () => {
    const router = await open("/fixtures?page=3");
    filter("League").focus();
    vi.mocked(window.scrollTo).mockClear();
    await choose("League", "First League");

    expect(router.state.location.search).toBe("?league=first-league");
    expect(document.activeElement).toBe(filter("League"));
    expect(window.scrollTo).not.toHaveBeenCalled();
  });

  test("never hide a league that does not exist", async () => {
    simulateFetch(async (_signal, url) => {
      if (url.startsWith("/api/v1/fixtures")) {
        const message = "There is no league with the code nowhere";
        const error = { code: "league_not_found", message, details: [] };
        return Response.json({ error }, { status: 404 });
      }
      return Response.json(url === "/api/v1/leagues" ? LEAGUES : []);
    });
    await open("/fixtures?league=nowhere");

    expect(shown("League")).toBe("nowhere");
    expect(matches().getByRole("alert").textContent).toContain("no league with the code nowhere");
  });

  test.each([
    ["2030", 2030],
    ["1900", 1900],
    ["2099", 2099],
    [null, null],
    ["", null],
    ["abc", null],
    ["2030/31", null],
    ["203", null],
    ["20300", null],
    ["1e3", null],
  ])("the season %j is read as %j", (text, season) => {
    expect(readSeason(text)).toBe(season);
  });

  test("a season that cannot exist is not applied, and the filter shows it", async () => {
    await open("/fixtures?season=abc");

    expect(shown("Season")).toBe("All seasons");
    expect(fixtureRequests()).toEqual(["/api/v1/fixtures?limit=20&offset=0"]);
  });
});

describe("the pages", () => {
  test("cover every match once", async () => {
    const router = await open("/fixtures");
    const seen: (string | null)[] = [];
    const links = () =>
      within(matches().getByRole("navigation", { name: "Pages" }))
        .getAllByRole("link")
        .map((link) => link.textContent);
    const collect = () => seen.push(...rows().map((row) => within(row).getByRole("link").textContent));

    collect();
    expect(links()).toEqual(["Next"]);
    await click("Next");
    collect();
    expect(links()).toEqual(["Previous", "Next"]);
    expect(matches().getByText("Page 2 of 3")).toBeTruthy();
    await click("Next");
    collect();
    expect(links()).toEqual(["Previous"]);
    expect(summary()).toBe("Matches 41 to 50 of 50");

    expect(seen).toEqual(FIXTURES.map(({ id }) => `Home ${id} v Away ${id}`));
    await click("Previous");
    await click("Previous");
    // The first page has only one address.
    expect(router.state.location.search).toBe("");
  });

  test("keep the filters", async () => {
    const router = await open("/fixtures?league=first-league&season=2030");
    await click("Next");

    expect(router.state.location.search).toBe("?league=first-league&season=2030&page=2");
    expect(summary()).toBe("Matches 21 to 40 of 45");
  });

  test("move the keyboard to the new matches, and the window to the top", async () => {
    await open("/fixtures");
    screen.getByRole("link", { name: "Next" }).focus();
    vi.mocked(window.scrollTo).mockClear();
    await click("Next");

    expect(document.activeElement).toBe(screen.getByRole("region", { name: "Matches" }));
    expect(window.scrollTo).toHaveBeenCalledWith(0, 0);
  });

  test("are not offered when everything fits on one", async () => {
    fetch = simulateBackend(LEAGUES, FIXTURES.slice(0, PAGE_SIZE));
    await open("/fixtures");

    expect(rows()).toHaveLength(PAGE_SIZE);
    expect(matches().queryByRole("navigation")).toBeNull();
  });

  test("say when the address asks for one that does not exist", async () => {
    const router = await open("/fixtures?league=first-league&page=99");
    expect(matches().getByText("This list has no page 99.")).toBeTruthy();
    expect(matches().queryByRole("list")).toBeNull();

    await click("Go to the first page");
    expect(router.state.location.search).toBe("?league=first-league");
    expect(rows()).toHaveLength(20);
  });

  test.each([
    ["7", 7],
    [String(MAX_PAGE), MAX_PAGE],
    [String(MAX_PAGE + 1), 1],
    [null, 1],
    ["", 1],
    ["0", 1],
    ["-2", 1],
    ["1.5", 1],
    ["1e3", 1],
    ["007", 1],
    ["abc", 1],
    ["99999999999999999999", 1],
  ])("the page %j is read as %j", (text, page) => {
    expect(readPage(text)).toBe(page);
  });

  test("have the limits of the API", () => {
    const parameters = openapi.paths["/api/v1/fixtures"].get.parameters;
    const maximum = (name: string) => parameters.find((item) => item.name === name)!.schema.maximum;

    expect((MAX_PAGE - 1) * PAGE_SIZE).toBe(maximum("offset"));
    expect(PAGE_SIZE).toBeLessThanOrEqual(maximum("limit")!);
  });
});

describe("without matches", () => {
  test("says so, without a number or an error", async () => {
    fetch = simulateBackend(LEAGUES, []);
    await open("/fixtures");

    const region = screen.getByRole("region", { name: "Matches" });
    expect(region.textContent).toBe("There are no upcoming matches.");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("the filters can be removed", async () => {
    const router = await open("/fixtures?season=2029&page=2");
    expect(matches().getByText("There are no upcoming matches for these filters.")).toBeTruthy();

    await click("Show all matches");
    expect(router.state.location.search).toBe("");
    expect(shown("Season")).toBe("All seasons");
    expect(summary()).toBe("Matches 1 to 20 of 50");
    expect(document.activeElement).toBe(screen.getByRole("region", { name: "Matches" }));
  });
});

describe("while waiting and after a failure", () => {
  /** Everything works, except the addresses that start with this path. */
  function simulateProblem(path: string, answer: (signal: AbortSignal) => Promise<Response>) {
    const working = simulateBackend(LEAGUES, FIXTURES).getMockImplementation()!;
    let broken = true;
    const mock = simulateFetch((signal, url) =>
      broken && url.startsWith(path) ? answer(signal) : working(url, { signal }),
    );
    return { mock, repair: () => void (broken = false) };
  }
  const refuse = () => Promise.reject(new TypeError("Failed to fetch"));

  test("the filters can already be used", async () => {
    simulateProblem("/api/v1/fixtures", noAnswerYet);
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/fixtures"] })} />);

    expect(matches().getByRole("status").textContent).toBe("Loading the matches…");
    expect(await screen.findByRole("option", { name: "First League" })).toBeTruthy();
    expect(matches().queryByRole("listitem")).toBeNull();
  });

  test("the page is already as long as the list, so Back finds the earlier position", async () => {
    // jsdom has no layout. The position itself was checked in a real browser.
    simulateProblem("/api/v1/fixtures", noAnswerYet);
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/fixtures"] })} />);
    const region = () => screen.getByRole("region", { name: "Matches" });
    expect(region().className).toContain("min-h-");
    cleanup();

    simulateBackend(LEAGUES, []);
    await open("/fixtures");
    expect(region().className).not.toContain("min-h-");
  });

  test("the earlier list is not shown under new filters", async () => {
    await open("/fixtures");
    simulateProblem("/api/v1/fixtures", noAnswerYet);
    await act(async () => {
      fireEvent.change(filter("League"), { target: { value: "second-league" } });
    });

    expect(matches().getByRole("status").textContent).toBe("Loading the matches…");
    expect(matches().queryByRole("listitem")).toBeNull();
  });

  test("Try again repeats the same request and keeps the filters", async () => {
    const { mock, repair } = simulateProblem("/api/v1/fixtures", refuse);
    const router = await open("/fixtures?league=first-league&page=2");
    expect(matches().getByRole("alert").textContent).toContain("not reachable");
    expect(shown("League")).toBe("First League");
    expect(router.state.location.search).toBe("?league=first-league&page=2");

    repair();
    fireEvent.click(matches().getByRole("button", { name: "Try again" }));
    await settled();
    expect(summary()).toBe("Matches 21 to 40 of 45");
    const urls = mock.mock.calls.map(([url]) => url).filter((url) => url.includes("fixtures"));
    expect(urls).toHaveLength(2);
    expect(urls[0]).toBe(urls[1]);
  });

  test("with the backend stopped, the page shows one error, and not one for each filter", async () => {
    simulateProblem("/", refuse);
    await open("/fixtures?league=first-league&season=2030");

    const page = within(screen.getByRole("main"));
    expect(page.getAllByRole("button", { name: "Try again" })).toHaveLength(1);
    expect(page.queryByText("The choices could not be loaded.")).toBeNull();
    // The filters still say what is applied, and do not refer to a text that is not there.
    expect([shown("League"), shown("Season")]).toEqual(["first-league", "2030"]);
    expect(filter("League").hasAttribute("aria-describedby")).toBe(false);
    expect(filter("Season").hasAttribute("aria-describedby")).toBe(false);
    // The banner and the status keep their own.
    expect(screen.getAllByRole("button", { name: "Try again" })).toHaveLength(3);
  });

  test("Try again at the matches also repairs the seasons, and the banner the leagues", async () => {
    const { mock, repair } = simulateProblem("/", refuse);
    await open("/fixtures");
    repair();
    mock.mockClear();
    fireEvent.click(matches().getByRole("button", { name: "Try again" }));
    await settled();

    expect(mock.mock.calls.map(([url]) => url).toSorted()).toEqual([
      "/api/v1/fixtures?limit=20&offset=0",
      "/api/v1/seasons",
    ]);
    expect(rows()).toHaveLength(20);
    await choose("Season", "2030/31");
    // Only the leagues are still missing, so now their filter says it.
    const page = within(screen.getByRole("main"));
    expect(page.getAllByText("The choices could not be loaded.")).toHaveLength(1);
    expect(filter("League").hasAttribute("aria-describedby")).toBe(true);

    const banner = within(screen.getByRole("region", { name: "Data freshness" }));
    fireEvent.click(banner.getByRole("button", { name: "Try again" }));
    await settled();
    expect(page.queryByText("The choices could not be loaded.")).toBeNull();
    await choose("League", "Second League");
    expect(summary()).toBe("Matches 1 to 5 of 5");
  });

  test("Try again at the matches does not read again the seasons that are already known", async () => {
    const { mock, repair } = simulateProblem("/api/v1/fixtures", refuse);
    await open("/fixtures");
    repair();
    mock.mockClear();
    fireEvent.click(matches().getByRole("button", { name: "Try again" }));
    await settled();

    expect(mock.mock.calls.map(([url]) => url)).toEqual(["/api/v1/fixtures?limit=20&offset=0"]);
  });

  test.each([
    ["Season", "/api/v1/seasons", "2030", "2030/31"],
    ["League", "/api/v1/leagues", "second-league", "Second League"],
  ])("a problem of the filter %s does not hide the matches", async (label, path, value, text) => {
    const { repair } = simulateProblem(path, refuse);
    await open(`/fixtures?${label.toLowerCase()}=${value}`);
    expect(rows().length).toBeGreaterThan(0);
    // Without the choices, the filter still says what is applied.
    expect(shown(label)).toBe(value);
    const problem = document.getElementById(filter(label).getAttribute("aria-describedby")!)!;
    expect(problem.textContent).toBe("The choices could not be loaded.");

    repair();
    const button = within(problem.parentElement!).getByRole("button", { name: "Try again" });
    button.focus();
    fireEvent.click(button);
    expect(document.activeElement).toBe(filter(label));
    await settled();
    await vi.waitFor(() => expect(shown(label)).toBe(text));
    expect(filter(label).hasAttribute("aria-describedby")).toBe(false);
  });
});
