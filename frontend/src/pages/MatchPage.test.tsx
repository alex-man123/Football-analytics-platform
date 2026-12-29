import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

import openapi from "../../openapi.json";
import type { components } from "../api/schema";
import { formatMoment } from "../dates";
import { routes } from "../routes";
import {
  answerError,
  inventedForm,
  inventedLeague,
  inventedMatch,
  NO_MATCHES,
  noAnswerYet,
  READ_AT_START,
  simulateBackend,
  simulateFetch,
} from "../test/fetch";
import { MAX_MATCH_ID, readMatchId } from "./MatchPage";

type Schemas = components["schemas"];
type Match = Schemas["MatchDetail"];
type Form = Schemas["TeamFormAnswer"];

const LEAGUES = [inventedLeague("Invented League")];
const KICKOFF = "2030-09-14T15:00:00Z";
// The teams of inventedMatch(7).
const HOME = { id: 14, name: "Home 7" };
const AWAY = { id: 15, name: "Away 7" };

let fetch: ReturnType<typeof simulateFetch>;

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
});

const settled = () =>
  vi.waitFor(() => expect(screen.queryByText(/^(Loading|Checking)/)).toBeNull());

async function open(address = "/matches/7") {
  const router = createMemoryRouter(routes, { initialEntries: [address] });
  render(<RouterProvider router={router} />);
  await settled();
  return router;
}
async function openMatch(match: Partial<Match>, forms: Form[] = []) {
  fetch = simulateBackend(LEAGUES, [], [inventedMatch(7, match)], forms);
  return open();
}

const region = (name: string) => within(screen.getByRole("region", { name }));
const text = (name: string) => screen.getByRole("region", { name }).textContent;
const main = () => screen.getByRole("main").textContent;
const teams = () => screen.getByRole("heading", { level: 2, name: /Home 7/ }).textContent;
/** A value from the list of facts about the match. */
const fact = (name: string) =>
  region("Match").queryByText(name, { selector: "dt" })?.nextElementSibling?.textContent;
const requests = () => fetch.mock.calls.map(([url]) => url);
const formRequests = () => requests().filter((url) => url.includes("/form"));

async function click(role: "link" | "button", name: string) {
  await act(async () => void fireEvent.click(screen.getByRole(role, { name })));
  await settled();
}

describe("the ID of a match in the address", () => {
  test.each([
    ["1", 1],
    ["2831", 2831],
    [String(MAX_MATCH_ID), MAX_MATCH_ID],
  ])("%s is accepted", (text, id) => {
    expect(readMatchId(text)).toBe(id);
  });

  test.each([undefined, "", "0", "-1", "+1", "1.5", "1e3", "0x7", " 7", "007", "abc", "7a", "٧"])(
    "%j is refused",
    (text) => {
      expect(readMatchId(text)).toBeNull();
    },
  );

  test("the limits are the ones of the API", () => {
    const id = openapi.paths["/api/v1/matches/{match_id}"].get.parameters[0]!.schema;
    expect(id).toMatchObject({ type: "integer", minimum: 1, maximum: MAX_MATCH_ID });
    expect(readMatchId(String(MAX_MATCH_ID + 1))).toBeNull();
  });
});

describe("the match", () => {
  test("shows who plays, where and when", async () => {
    await openMatch({ matchday: 12 });

    expect(teams()).toBe("Home 7 v Away 7");
    expect(text("Match")).toContain("Invented League · 2030/31 · Matchday 12");
    expect(fact("Kick-off")).toBe(formatMoment(KICKOFF));
    expect(text("Match")).toContain("Times are in your time zone.");
  });

  test("invents no hour and no matchday when they are not known", async () => {
    await openMatch({
      kickoff_at: "2030-09-14T00:00:00Z",
      kickoff_confirmed: false,
      matchday: null,
    });

    expect(fact("Kick-off")).toBe("14 Sept 2030 · Time to be confirmed");
    expect(main()).not.toContain("Matchday");
    expect(main()).not.toContain("00:00");
  });

  test.each([
    ["upcoming", "Upcoming"],
    ["awaiting_result", "Awaiting result — no result has been reported yet"],
    ["postponed", "Postponed"],
    ["cancelled", "Cancelled"],
  ] as const)("%s has a state and no score", async (status, state) => {
    await openMatch({ status });

    expect(fact("State")).toBe(state);
    expect(teams()).toBe("Home 7 v Away 7");
    expect(fact("Result")).toBeUndefined();
    expect(text("Match")).not.toMatch(/[0-9]-[0-9]|Goals|live|progress|started/i);
  });

  test.each([
    [{ home: 2, away: 1 }, "Home 7 2-1 Away 7"],
    [{ home: 0, away: 3 }, "Home 7 0-3 Away 7"],
    // A real result, not a missing one.
    [{ home: 0, away: 0 }, "Home 7 0-0 Away 7"],
  ])("a finished match shows its score %j", async (score, expected) => {
    await openMatch({ status: "finished", score, validation_status: "verified" });

    expect(teams()).toBe(expected);
    expect(text("Match")).toContain("Goals after 90 minutes");
    expect(fact("State")).toBe("Finished");
    expect(fact("Result")).toBe("Verified result");
  });

  test.each([
    ["pending", "The result is not verified"],
    ["rejected", "The result was not accepted"],
  ] as const)("a score that is %s is not shown as verified", async (validation_status, check) => {
    await openMatch({ status: "finished", score: { home: 1, away: 0 }, validation_status });
    expect(fact("Result")).toBe(check);
  });
});

function report(source: Partial<Schemas["SourceRecord"]>): Schemas["SourceRecord"] {
  return {
    provider: "first",
    is_current: true,
    status: "finished",
    kickoff_at: KICKOFF,
    kickoff_confirmed: true,
    score: { home: 2, away: 1 },
    first_seen_at: "2030-09-15T08:00:00Z",
    last_seen_at: "2030-09-20T08:00:00Z",
    ...source,
  };
}
const RESULT = { status: "finished", score: { home: 2, away: 1 } } as const;
const DISPUTED = "Warning: the result is disputed";
const DIFFERENT = "Differences between the reports";

describe("the reports of the providers", () => {
  test("that give different scores are a visible conflict, with every reported value", async () => {
    await openMatch({
      ...RESULT,
      validation_status: "conflict",
      differences: [
        {
          field: "score",
          problem: "The reported results are different",
          rule: "highest-priority provider, first reported result",
          chosen: "2-1",
          reported: [
            { provider: "first", value: "2-1" },
            { provider: "second", value: "2-2" },
          ],
        },
      ],
      sources: [report({}), report({ provider: "second", score: { home: 2, away: 2 } })],
    });

    expect(fact("Result")).toBe("Disputed result: the reports contradict each other");
    expect(text(DISPUTED)).toContain("it is not confirmed, and the models do not use it");
    expect(text(DISPUTED)).toContain("The reported results are different.");
    const values = region(DISPUTED).getAllByText(/reported:/).map((item) => item.textContent);
    expect(values).toEqual(["first reported: 2-1", "second reported: 2-2"]);
    expect(text(DISPUTED)).toContain("Shown on this page: 2-1");
    expect(text(DISPUTED)).toContain("Rule: highest-priority provider, first reported result.");
    // No provider is called the right one.
    expect(main()).not.toMatch(/correct|right|wrong/i);
    expect(screen.queryByRole("region", { name: DIFFERENT })).toBeNull();
    expect(text("Data sources")).not.toContain("No conflict");
  });

  test("that give another day or status are a conflict, in words and in local time", async () => {
    await openMatch({
      ...RESULT,
      validation_status: "conflict",
      differences: [
        {
          field: "status",
          problem: "The match was not played",
          rule: "a reported result is kept",
          chosen: "finished",
          reported: [
            { provider: "first", value: "finished" },
            { provider: "second", value: "postponed" },
          ],
        },
        {
          field: "kickoff_at",
          problem: "The days are different",
          rule: "a confirmed time",
          chosen: "2030-09-14T15:00:00+00:00",
          reported: [
            { provider: "first", value: "2030-09-14T15:00:00+00:00" },
            { provider: "second", value: "2030-09-16" },
          ],
        },
      ],
    });

    const items = region(DISPUTED).getAllByText(/reported:/).map((item) => item.textContent);
    expect(items).toEqual([
      "first reported: Finished",
      "second reported: Postponed",
      `first reported: ${formatMoment(KICKOFF)}`,
      "second reported: 16 Sept 2030 · Time to be confirmed",
    ]);
    expect(text(DISPUTED)).toContain(`Shown on this page: ${formatMoment(KICKOFF)}`);
    const names = region(DISPUTED).getAllByRole("heading", { level: 3 });
    expect(names.map((name) => name.textContent)).toEqual(["Status", "Kick-off"]);
  });

  test("with a slightly different hour are not a conflict", async () => {
    await openMatch({
      ...RESULT,
      validation_status: "verified",
      differences: [
        {
          field: "kickoff_at",
          problem: null,
          rule: "highest-priority provider for the schedule",
          chosen: "2030-09-14T15:00:00+00:00",
          reported: [
            { provider: "first", value: "2030-09-14T15:00:00+00:00" },
            { provider: "second", value: "2030-09-14T16:00:00+00:00" },
          ],
        },
      ],
      sources: [report({}), report({ provider: "second", kickoff_at: "2030-09-14T16:00:00Z" })],
    });

    expect(text(DIFFERENT)).toContain("This difference does not put the result in doubt.");
    expect(text(DIFFERENT)).toContain(`second reported: ${formatMoment("2030-09-14T16:00:00Z")}`);
    expect(fact("Result")).toBe("Verified result");
    expect(main()).not.toMatch(/disputed|warning: the result/i);
  });

  test("with a field or a value that this page does not know are shown as they are", async () => {
    const reported = [{ provider: "first", value: "later" }];
    await openMatch({
      ...RESULT,
      validation_status: "conflict",
      differences: [
        { field: "stadium", problem: null, rule: "none", chosen: "later", reported },
        { field: "kickoff_at", problem: null, rule: "none", chosen: "later", reported },
        { field: "status", problem: null, rule: "none", chosen: "later", reported },
      ],
    });

    const names = region(DISPUTED).getAllByRole("heading", { level: 3 });
    expect(names.map((name) => name.textContent)).toEqual(["stadium", "Kick-off", "Status"]);
    expect(region(DISPUTED).getAllByText("first reported:")).toHaveLength(3);
    expect(main()).not.toContain("Invalid Date");
  });

  test("in conflict without details still give a warning", async () => {
    await openMatch({ ...RESULT, validation_status: "conflict", sources: [report({})] });

    expect(text(DISPUTED)).toContain("The reports contradict each other.");
    expect(text("Data sources")).not.toMatch(/No conflict|Only one provider/);
  });

  test.each<[string, Partial<Match>, string]>([
    ["agree", { sources: [report({}), report({ provider: "second" })] }, "No conflict was found"],
    [
      "come from one provider",
      { sources: [report({ is_current: false }), report({})] },
      "Only one provider reported this match",
    ],
    [
      "have no result yet",
      {
        status: "upcoming",
        score: null,
        validation_status: "pending",
        sources: [report({}), report({ provider: "second" })],
      },
      "The reports are compared after a result is reported.",
    ],
  ])("that %s cause no warning", async (_name, match, comparison) => {
    await openMatch({ ...RESULT, validation_status: "verified", ...match });

    expect(text("Data sources")).toContain(comparison);
    expect(screen.queryByRole("region", { name: DISPUTED })).toBeNull();
    expect(screen.queryByRole("region", { name: DIFFERENT })).toBeNull();
  });

  test("are listed with their history, and missing values are named", async () => {
    await openMatch({
      ...RESULT,
      validation_status: "verified",
      sources: [
        report({
          is_current: false,
          status: "scheduled",
          score: null,
          kickoff_at: "2030-09-14T00:00:00Z",
          kickoff_confirmed: false,
        }),
        report({ score: { home: 0, away: 0 } }),
        report({ provider: "second", status: null, score: null, kickoff_at: null }),
      ],
    });

    const seen =
      `First seen ${formatMoment("2030-09-15T08:00:00Z")}, ` +
      `last seen ${formatMoment("2030-09-20T08:00:00Z")}`;
    const lines = region("Data sources")
      .getAllByRole("listitem")
      .map((item) => [...item.children].map((line) => line.textContent));
    expect(lines).toEqual([
      [
        "first · Earlier report, changed or removed since",
        "Scheduled · No score · 14 Sept 2030 · Time to be confirmed",
        seen,
      ],
      ["first", `Finished · 0-0 · ${formatMoment(KICKOFF)}`, seen],
      ["second", "No valid status · No score · No kick-off", seen],
    ]);
  });

  test("can be missing", async () => {
    await openMatch({ sources: [] });
    expect(text("Data sources")).toContain("No report is saved for this match.");
  });
});

const HOME_FORM = inventedForm(HOME, {
  overall: {
    matches: 3,
    wins: 1,
    draws: 1,
    losses: 1,
    average_points: 4 / 3,
    average_goals_for: 1,
    average_goals_against: 5 / 3,
    average_goal_difference: -2 / 3,
  },
  // Different numbers in every column and row, so none can take the place of another.
  home: {
    matches: 6,
    wins: 3,
    draws: 1,
    losses: 2,
    average_points: 10 / 6,
    average_goals_for: 2.5,
    average_goals_against: 0.5,
    average_goal_difference: 2,
  },
  recent_matches: [
    {
      match_id: 103,
      kickoff_at: "2030-08-30T15:00:00Z",
      kickoff_confirmed: true,
      venue: "home",
      opponent: { id: 91, name: "Third" },
      goals_for: 3,
      goals_against: 0,
      outcome: "win",
    },
    {
      match_id: 102,
      kickoff_at: "2030-08-23T00:00:00Z",
      kickoff_confirmed: false,
      venue: "away",
      opponent: { id: 92, name: "Second" },
      goals_for: 0,
      goals_against: 0,
      outcome: "draw",
    },
    {
      match_id: 101,
      kickoff_at: "2030-08-16T15:00:00Z",
      kickoff_confirmed: true,
      venue: "away",
      opponent: { id: 93, name: "First" },
      goals_for: 0,
      goals_against: 5,
      outcome: "loss",
    },
  ],
  relevant_matches: 20,
  cold_start: false,
});

describe("the form of the teams", () => {
  test("shows the matches from the newest, with the outcome in words", async () => {
    await openMatch({}, [HOME_FORM]);

    const rows = region("Form of Home 7").getAllByRole("listitem").map((row) => row.textContent);
    expect(rows).toEqual([
      `Win 3-0 Home v Third${formatMoment("2030-08-30T15:00:00Z")}`,
      "Draw 0-0 Away v Second23 Aug 2030 · Time to be confirmed",
      `Loss 0-5 Away v First${formatMoment("2030-08-16T15:00:00Z")}`,
    ]);
    expect(text("Form of Home 7")).toContain("newest first");
    const links = region("Form of Home 7").getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
      "/matches/103",
      "/matches/102",
      "/matches/101",
    ]);
  });

  test("shows the averages of the API, and says when there is none", async () => {
    await openMatch({}, [HOME_FORM]);

    const table = region("Form of Home 7").getAllByRole("row");
    expect(table.map((row) => [...row.children].map((cell) => cell.textContent))).toEqual([
      ["", "All", "Home", "Away"],
      ["Matches", "3", "6", "0"],
      ["Wins", "1", "3", "0"],
      ["Draws", "1", "1", "0"],
      ["Losses", "1", "2", "0"],
      ["Points per match", "1.33", "1.67", "No data"],
      ["Goals scored per match", "1.00", "2.50", "No data"],
      ["Goals conceded per match", "1.67", "0.50", "No data"],
      ["Goal difference per match", "-0.67", "2.00", "No data"],
    ]);
    expect(region("Form of Home 7").getByRole("table", { name: /own latest matches/ })).toBeTruthy();
    expect(text("Form of Home 7")).not.toContain("Warning");
  });

  test("keeps the two teams apart", async () => {
    const away = inventedForm(AWAY, {
      overall: { ...NO_MATCHES, matches: 1, wins: 1, average_points: 3 },
      recent_matches: [{ ...HOME_FORM.recent_matches[0]!, opponent: { id: 94, name: "Fourth" } }],
      cold_start: false,
    });
    await openMatch({}, [away, HOME_FORM]);

    expect(text("Form of Home 7")).toContain("Third");
    expect(text("Form of Home 7")).not.toContain("Fourth");
    expect(text("Form of Away 7")).toContain("Fourth");
    const names = region("Team form").getAllByRole("heading", { level: 3 });
    expect(names.map((name) => name.textContent)).toEqual(["Home 7", "Away 7"]);
  });

  test.each(["upcoming", "postponed"] as const)(
    "is the current one for a match that is %s",
    async (status) => {
      await openMatch({ status });

      // Without a moment, the API uses the present.
      expect(formRequests()).toEqual(["/api/v1/teams/14/form", "/api/v1/teams/15/form"]);
      expect(text("Team form")).toContain("Current form, from the results known now.");
      const moment = `Results known on ${formatMoment("2030-09-01T12:00:00Z")}`;
      expect(text("Form of Home 7")).toContain(moment);
      expect(text("Form of Away 7")).toContain(moment);
    },
  );

  test.each(["finished", "awaiting_result", "cancelled"] as const)(
    "is the one before the kick-off for a match that is %s",
    async (status) => {
      await openMatch({ status });

      const before = encodeURIComponent(KICKOFF);
      expect(formRequests()).toEqual([
        `/api/v1/teams/14/form?before=${before}`,
        `/api/v1/teams/15/form?before=${before}`,
      ]);
      expect(text("Team form")).toContain(
        `Form before the scheduled kick-off of this match: ${formatMoment(KICKOFF)}. ` +
          "Later results are not included.",
      );
      expect(text("Team form")).not.toMatch(/current|known on/i);
    },
  );

  test("shows no invented hour when the kick-off is not confirmed", async () => {
    await openMatch(
      {
        status: "awaiting_result",
        kickoff_at: "2030-09-14T00:00:00Z",
        kickoff_confirmed: false,
      },
      [inventedForm(HOME, { before: "2030-09-14T00:00:00Z" })],
    );

    expect(text("Team form")).toContain("14 Sept 2030 · Time to be confirmed");
    expect(text("Team form")).not.toMatch(/[0-9]{2}:[0-9]{2}/);
  });

  test.each([
    [1, "1 result of this team is overdue or in conflict, so this form is not complete."],
    [11, "11 results of this team are overdue or in conflict, so this form is not complete."],
  ])("warns about %i missing results", async (missing_results, warning) => {
    await openMatch({}, [{ ...HOME_FORM, missing_results }]);

    expect(text("Form of Home 7")).toContain(`Warning: ${warning}`);
    expect(text("Form of Away 7")).not.toContain("Warning");
  });

  test.each([
    [0, "0 known matches"],
    [1, "1 known match in"],
    [7, "7 known matches"],
  ])("warns about a short history of %i", async (relevant_matches, known) => {
    await openMatch({}, [{ ...HOME_FORM, cold_start: true, relevant_matches }]);
    expect(text("Form of Home 7")).toContain(`Warning: Little recent history: ${known}`);
  });

  test("says when no result is known, without numbers that look like results", async () => {
    await openMatch({}, [inventedForm(HOME, { missing_results: 2 })]);
    const form = region("Form of Home 7");

    expect(form.getByText("No earlier result of this team is known.")).toBeTruthy();
    expect(form.queryByRole("table")).toBeNull();
    expect(text("Form of Home 7")).not.toMatch(/[0-9]-[0-9]|Little recent history/);
    expect(text("Form of Home 7")).toContain("2 results of this team are overdue");
  });
});

describe("moving between pages", () => {
  test("a match in the form opens its own analysis, and nothing of the first one stays", async () => {
    fetch = simulateBackend(
      LEAGUES,
      [],
      [
        inventedMatch(7),
        inventedMatch(103, { status: "finished", score: { home: 3, away: 0 }, validation_status: "verified" }),
      ],
      [HOME_FORM],
    );
    const router = await open();
    await click("link", "Third");

    expect(router.state.location.pathname).toBe("/matches/103");
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
    expect(text("Match")).toContain("Home 103 3-0 Away 103");
    expect(main()).not.toContain("Home 7");
  });

  test("the largest ID reaches the API", async () => {
    fetch = simulateBackend(LEAGUES);
    await open(`/matches/${MAX_MATCH_ID}`);
    const ofThePage = requests().filter((url) => !READ_AT_START.includes(url));
    expect(ofThePage).toEqual([`/api/v1/matches/${MAX_MATCH_ID}`]);
  });
});

/** The real answers, except where the test decides something else. */
function simulateExcept(special: (url: string, signal: AbortSignal) => Promise<Response> | null) {
  const usual = simulateBackend(LEAGUES, [], [inventedMatch(7)], [HOME_FORM]);
  fetch = simulateFetch((signal, url) => special(url, signal) ?? usual(url, { signal }));
}
const failure = () => Promise.resolve(answerError(503, "database_unavailable", "No database"));
// jsdom has no layout. That "Back" returns to the right place was checked in a real browser.
const roomFor = (loading: string) =>
  screen.getByText(loading).closest("main [class*='min-h-[']") !== null;
const alerts = () => within(screen.getByRole("main")).queryAllByRole("alert");

describe("while something is missing", () => {
  test("the page says that the match is loading, and does not ask for the form yet", async () => {
    simulateExcept((url, signal) => (url === "/api/v1/matches/7" ? noAnswerYet(signal) : null));
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/matches/7"] })} />);
    await screen.findByText("Connected");

    expect(screen.getByText("Loading the match…").getAttribute("role")).toBe("status");
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Match Analysis");
    expect(formRequests()).toEqual([]);
    expect(roomFor("Loading the match…")).toBe(true);
  });

  test("the match is visible while the forms are loading, with one message", async () => {
    simulateExcept((url, signal) => (url.includes("/form") ? noAnswerYet(signal) : null));
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/matches/7"] })} />);

    expect(await screen.findByText("Loading the form of both teams…")).toBeTruthy();
    expect(teams()).toBe("Home 7 v Away 7");
    expect(region("Team form").getAllByRole("status")).toHaveLength(1);
    expect(roomFor("Loading the form of both teams…")).toBe(true);
  });

  test("one form is visible while the other one is loading", async () => {
    simulateExcept((url, signal) => (url.includes("/15/form") ? noAnswerYet(signal) : null));
    render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/matches/7"] })} />);

    expect(await screen.findByText("Loading the form of Away 7…")).toBeTruthy();
    expect(text("Form of Home 7")).toContain("Third");
    expect(roomFor("Loading the form of Away 7…")).toBe(true);
    // Only the part that is still loading.
    expect(region("Form of Home 7").getByRole("table").closest("[class*='min-h-[']")).toBeNull();
  });

  test("a match that does not exist has a clear message and a way out", async () => {
    fetch = simulateBackend(LEAGUES);
    const router = await open();

    expect(main()).toContain("There is no match with the number 7.");
    expect(alerts()).toEqual([]);
    expect(within(screen.getByRole("main")).queryByRole("button")).toBeNull();
    expect(formRequests()).toEqual([]);
    await click("link", "Go to the Fixtures");
    expect(router.state.location.pathname).toBe("/fixtures");
  });

  test("the match that cannot be read gives one error, and can be read again", async () => {
    let isBroken = true;
    simulateExcept((url) => (url === "/api/v1/matches/7" && isBroken ? failure() : null));
    await open();

    expect(alerts().map((alert) => alert.textContent)).toEqual([
      "The backend answered with an error (HTTP 503): No database",
    ]);
    expect(formRequests()).toEqual([]);

    isBroken = false;
    await click("button", "Try again");
    expect(teams()).toBe("Home 7 v Away 7");
    expect(alerts()).toEqual([]);
  });

  test("another error 404 can be tried again", async () => {
    simulateExcept((url) =>
      url === "/api/v1/matches/7" ? Promise.resolve(new Response("", { status: 404 })) : null,
    );
    await open();

    expect(alerts()).toHaveLength(1);
    expect(main()).not.toContain("There is no match");
  });

  test("an answer in the wrong form is not shown", async () => {
    simulateExcept((url) =>
      url === "/api/v1/matches/7"
        ? Promise.resolve(Response.json({ ...inventedMatch(7), status: "live" }))
        : null,
    );
    await open();

    expect(alerts()[0]!.textContent).toContain("not in the expected form");
    expect(main()).not.toContain("Home 7");
  });

  test("a stopped API gives one error in the page", async () => {
    fetch = simulateFetch(() => Promise.reject(new TypeError("Failed to fetch")));
    await open();

    expect(alerts()).toHaveLength(1);
    expect(alerts()[0]!.textContent).toContain("not reachable");
  });

  test.each([
    [14, "Home 7", "Away 7"],
    [15, "Away 7", "Home 7"],
  ])("the form of team %i that fails keeps the rest of the page", async (id, failed, other) => {
    let isBroken = true;
    simulateExcept((url) => (url.includes(`/${id}/form`) && isBroken ? failure() : null));
    await open();

    expect(alerts()).toHaveLength(1);
    expect(region(`Form of ${failed}`).getByRole("alert")).toBeTruthy();
    expect(text(`Form of ${other}`)).toContain("Results known on");
    expect(teams()).toBe("Home 7 v Away 7");
    expect(screen.getByRole("region", { name: "Data sources" })).toBeTruthy();

    isBroken = false;
    const before = requests().length;
    await click("button", "Try again");
    expect(requests().slice(before)).toEqual([`/api/v1/teams/${id}/form`]);
    expect(text(`Form of ${failed}`)).toContain("Results known on");
    expect(alerts()).toEqual([]);
  });

  test("two forms that fail give one error, and one click repairs both", async () => {
    let isBroken = true;
    simulateExcept((url) => (url.includes("/form") && isBroken ? failure() : null));
    await open();

    expect(alerts()).toHaveLength(1);
    expect(teams()).toBe("Home 7 v Away 7");

    isBroken = false;
    const before = requests().length;
    await click("button", "Try again");
    expect(requests().slice(before)).toEqual(["/api/v1/teams/14/form", "/api/v1/teams/15/form"]);
    expect(alerts()).toEqual([]);
    expect(text("Form of Home 7")).toContain("Third");
    expect(text("Form of Away 7")).toContain("No earlier result");
    // The button is gone, and the keyboard stays in the section.
    expect(document.activeElement).toBe(screen.getByRole("region", { name: "Team form" }));
  });
});
