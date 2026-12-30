import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { beforeEach, describe, expect, test, vi } from "vitest";

import type { components } from "../api/schema";
import { formatMoment } from "../dates";
import { routes } from "../routes";
import {
  answerError,
  inventedLeague,
  inventedMatch,
  inventedPrediction,
  noAnswerYet,
  simulateBackend,
  simulateFetch,
} from "../test/fetch";
import { formatPercent } from "./ProbabilityBar";

type Schemas = components["schemas"];
type Prediction = Schemas["PredictionDetail"];
type Performance = Schemas["PerformanceItem"];
type Comparison = Schemas["Comparison"];

const LINES = [0.5, 1.5, 2.5, 3.5];

/** Other numbers in every market, so none can take the place of another. */
const GOALS: Partial<Prediction> = {
  outcome: { home: 0.41, draw: 0.33, away: 0.26 },
  expected_goals: { home: 1.126, away: 1.046 },
  over_under: [
    { line: 0.5, over: 0.871, under: 0.129 },
    { line: 1.5, over: 0.653, under: 0.347 },
    { line: 2.5, over: 0.37, under: 0.63 },
    { line: 3.5, over: 0.175, under: 0.825 },
  ],
  both_teams_to_score: { yes: 0.453, no: 0.547 },
};
const DIXON_COLES = inventedPrediction("dixon-coles", GOALS);
const POISSON = inventedPrediction("poisson", {
  ...GOALS,
  outcome: { home: 0.42, draw: 0.3, away: 0.28 },
  expected_goals: { home: 1.2, away: 1.3 },
  both_teams_to_score: { yes: 0.431, no: 0.569 },
});
const ELO = inventedPrediction("elo", { outcome: { home: 0.38, draw: 0.27, away: 0.35 } });
const ALL = [DIXON_COLES, POISSON, ELO];

const REFERENCE = ["counting", "1.0.0"] as const;

function compare(
  [model, version]: readonly [string, string],
  verdict: Comparison["verdict"] = "not_clear",
): Comparison {
  return { model, version, difference: -0.0794, low: -0.0976, high: 0.0018, verdict };
}

function result(
  model: string,
  market: Performance["market"],
  comparisons: Comparison[],
  version = "1.1.0",
  role: Schemas["ModelName"]["role"] = "comparison",
): Performance {
  return {
    model: { name: model, version, role },
    split: "holdout",
    market,
    league: null,
    season: null,
    period_start: "2028-08-15",
    period_end: "2030-05-24",
    sample_size: 1520,
    metrics: {},
    comparisons,
    limitations: null,
  };
}

const BASE = result(REFERENCE[0], "1x2", [], REFERENCE[1], "reference");
const DC = ["dixon-coles", "1.1.0"] as const;
const PO = ["poisson", "1.1.0"] as const;
const EL = ["elo", "1.1.0"] as const;
/** What the real results say: better on 1X2, not clear elsewhere, no difference between models. */
const PERFORMANCE: Performance[] = [
  result("dixon-coles", "1x2", [compare(PO), compare(EL), compare(REFERENCE, "better")]),
  result("poisson", "1x2", [compare(DC), compare(EL), compare(REFERENCE, "better")]),
  result("elo", "1x2", [compare(DC), compare(PO), compare(REFERENCE, "better")]),
  ...[...LINES.map((line) => `over_under_${line}` as const), "both_teams_to_score" as const].flatMap(
    (market) => [
      result("dixon-coles", market as Performance["market"], [compare(PO), compare(REFERENCE)]),
      result("poisson", market as Performance["market"], [compare(DC), compare(REFERENCE)]),
    ],
  ),
  BASE,
];

let fetch: ReturnType<typeof simulateFetch>;

beforeEach(() => {
  vi.stubGlobal("scrollTo", vi.fn());
});

const settled = () =>
  vi.waitFor(() => expect(screen.queryByText(/^(Loading|Checking)/)).toBeNull());

const show = () =>
  render(<RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/matches/7"] })} />);

type Answer = Partial<Omit<Schemas["MatchPredictions"], "match">>;
const backend = (answer: Answer, performance = PERFORMANCE) =>
  simulateBackend([inventedLeague("Invented League")], [], [inventedMatch(7)], [], answer, performance);

async function open(answer: Answer | Prediction[] = ALL, performance?: Performance[]) {
  fetch = backend(Array.isArray(answer) ? { predictions: answer } : answer, performance);
  show();
  await settled();
}

const region = (name: string) => within(screen.getByRole("region", { name }));
const text = (name: string) => screen.getByRole("region", { name }).textContent;
const boxes = () => within(screen.getByRole("list", { name: "State of the predictions" }));
const titles = () => boxes().getAllByRole("heading").map((title) => title.textContent);
const facts = (place = 0) => {
  const box = boxes().getAllByRole("heading")[place]!.parentElement!;
  const names = [...box.querySelectorAll("dt")];
  return Object.fromEntries(names.map((name) => [name.textContent, name.nextSibling!.textContent]));
};
const requests = (part: string) => fetch.mock.calls.map(([url]) => url).filter((url) => url.includes(part));
const alerts = () => within(screen.getByRole("main")).queryAllByRole("alert");
const verdict = (market: string) =>
  region(market).getByText("On past seasons:").parentElement!.textContent!.replace("On past seasons: ", "");

/** Each model of a market, with the text of every probability. */
function probabilities(market: string): string[][] {
  const models = screen.getByRole("region", { name: market }).querySelector("ul")!;
  return [...models.children].map((model) => [
    model.querySelector("p")!.textContent!,
    ...[...model.querySelectorAll("li")].map((part) => part.textContent!),
  ]);
}

describe("the markets", () => {
  test("show the 1X2 probabilities of the three models, in the order of the API", async () => {
    await open();

    expect(probabilities("1X2")).toEqual([
      ["Dixon-Coles", "Home win 41.0%", "Draw 33.0%", "Away win 26.0%"],
      ["Poisson", "Home win 42.0%", "Draw 30.0%", "Away win 28.0%"],
      ["Elo", "Home win 38.0%", "Draw 27.0%", "Away win 35.0%"],
    ]);
    expect(text("1X2")).toContain("Home: Home 7. Away: Away 7.");
    expect(requests("/predictions/")).toEqual(["/api/v1/predictions/7"]);
  });

  test("show every goal line and both teams to score, without Elo", async () => {
    await open();

    const expected = { "0.5": [87.1, 12.9], "1.5": [65.3, 34.7], "2.5": [37, 63], "3.5": [17.5, 82.5] };
    for (const [line, [over, under]] of Object.entries(expected)) {
      const parts = [`Over ${line} ${over!.toFixed(1)}%`, `Under ${line} ${under!.toFixed(1)}%`];
      expect(probabilities(`Over/Under ${line} goals`)).toEqual([
        ["Dixon-Coles", ...parts],
        ["Poisson", ...parts],
      ]);
    }
    expect(probabilities("Both teams to score")).toEqual([
      ["Dixon-Coles", "Yes 45.3%", "No 54.7%"],
      ["Poisson", "Yes 43.1%", "No 56.9%"],
    ]);
  });

  test("show the expected goals, and say that Elo has none", async () => {
    await open();

    const rows = region("Expected goals").getAllByRole("row");
    expect(rows.map((row) => [...row.children].map((cell) => cell.textContent))).toEqual([
      ["", "Home 7", "Away 7"],
      ["Dixon-Coles", "1.13", "1.05"],
      ["Poisson", "1.20", "1.30"],
      ["Elo", "Does not estimate goals"],
    ]);
  });

  test("that no model covers are left out, and no number is invented", async () => {
    await open([ELO]);

    expect(screen.queryByRole("region", { name: /Over\/Under|Both teams/ })).toBeNull();
    expect(probabilities("1X2")).toHaveLength(1);
    expect(text("Expected goals")).not.toMatch(/0\.00/);
  });

  test("are ordered by their goal line, also when a model has other lines", async () => {
    await open([
      inventedPrediction("poisson", { over_under: [{ line: 3.5, over: 0.2, under: 0.8 }] }),
      DIXON_COLES,
    ]);

    const names = screen.getAllByRole("region", { name: /Over\/Under/ });
    expect(names.map((item) => item.getAttribute("aria-label"))).toEqual(
      LINES.map((line) => `Over/Under ${line} goals`),
    );
    expect(probabilities("Over/Under 0.5 goals").map(([model]) => model)).toEqual(["Dixon-Coles"]);
  });

  test("have a picture that agrees with the numbers and is not read aloud", async () => {
    await open([DIXON_COLES]);

    const bar = screen.getByRole("region", { name: "1X2" }).querySelector("[aria-hidden]")!;
    const parts = [...bar.children] as HTMLElement[];
    expect(parts.map((part) => part.style.width)).toEqual(["41%", "33%", "26%"]);
    expect(new Set(parts.map((part) => part.className)).size).toBe(3);
    // The same colour beside the text.
    const labels = [...region("1X2").getAllByRole("listitem")].slice(1, 4);
    labels.forEach((label, place) =>
      expect(label.querySelector("span")!.className).toContain(parts[place]!.className),
    );
  });

  test.each([
    [0.35903, "35.9%"],
    [0, "0.0%"],
    [1, "100.0%"],
    // Not impossible, and not certain.
    [0.0004, "<0.1%"],
    [0.9996, ">99.9%"],
  ])("write %f as %s", (probability, expected) => {
    expect(formatPercent(probability)).toBe(expected);
  });
});

describe("the exact scores", () => {
  type Scores = NonNullable<Prediction["exact_scores"]>;
  /** Every score up to some goals, each with its own chance, in the order that the API promises. */
  function distribution(first: [home: number, away: number, probability: number][], most = 10): Scores {
    const scores = first.map(([home, away, probability]) => ({ home, away, probability }));
    for (let home = 0; home <= most; home++) {
      for (let away = 0; away <= most; away++) {
        if (scores.some((item) => item.home === home && item.away === away)) continue;
        scores.push({ home, away, probability: 1e-5 * (1 + (20 - home) / 100 + away / 10_000) });
      }
    }
    return scores.sort((a, b) => b.probability - a.probability);
  }
  // 2-1 and 1-2 differ, so a table with its sides exchanged is found.
  const FIRST: Parameters<typeof distribution>[0] = [
    [1, 1, 0.141], [0, 0, 0.1234], [2, 1, 0.0912], [1, 0, 0.0811], [1, 2, 0.0613],
    [0, 1, 0.0514], [2, 0, 0.0415], [0, 2, 0.0316], [2, 2, 0.0217], [3, 1, 0.0118],
    [5, 0, 0.0092], [0, 5, 0.0083], [6, 0, 0.0204], [0, 6, 0.0302],
  ];
  const DC_SCORES = { ...DIXON_COLES, exact_scores: distribution(FIRST) };
  const PO_SCORES = {
    ...POISSON,
    exact_scores: distribution([[0, 1, 0.1721], [1, 1, 0.1122], [0, 0, 0.0123]]),
  };
  const LOW = { "0-0": { predicted: 0.0717, observed: 0.052 }, "1-1": { predicted: 0.1106, observed: 0.1362 } };
  const saved = (model: string, low_scores: unknown, comparisons: Comparison[], version?: string) => ({
    ...result(model, "exact_score", comparisons, version),
    metrics: { low_scores },
  });
  const RESULTS = [
    ...PERFORMANCE,
    saved("dixon-coles", LOW, [compare(PO), compare(REFERENCE, "better")]),
    saved("poisson", { ...LOW, "0-0": { predicted: 0.0695, observed: 0.052 } }, [compare(DC), compare(REFERENCE, "better")]),
  ];

  const lists = () => region("Exact scores").getAllByRole("list").filter((list) => list.tagName === "OL");
  const listed = (place = 0) => within(lists()[place]!).getAllByRole("listitem").map((item) => item.textContent);
  const table = (place = 0) => region("Exact scores").getAllByRole("table")[place]!;
  const cells = (place = 0) =>
    [...table(place).querySelectorAll("tbody tr")].map((row) => [...row.querySelectorAll("td")]);
  const lowScores = () =>
    region("Exact scores").queryByRole("list", { name: "Low scores on past seasons" });

  test("show the ten most likely ones of each model, in the order of the API", async () => {
    await open([DC_SCORES, PO_SCORES, ELO], RESULTS);

    expect(listed()).toEqual([
      "1-1 14.1%", "0-0 12.3%", "2-1 9.1%", "1-0 8.1%", "1-2 6.1%",
      "0-1 5.1%", "2-0 4.2%", "0-2 3.2%", "0-6 3.0%", "2-2 2.2%",
    ]);
    expect(listed(1).slice(0, 3)).toEqual(["0-1 17.2%", "1-1 11.2%", "0-0 1.2%"]);
    expect(listed(1)).toHaveLength(10);
    expect(text("Exact scores")).toContain("The 10 most likely scores, in order");
    // Each table is under the name of its own model, and Elo does not estimate scores.
    const names = lists().map((list) => list.parentElement!.firstElementChild!.textContent);
    expect(names).toEqual(["Dixon-Coles", "Poisson"]);
    expect(region("Exact scores").getAllByRole("table")).toHaveLength(2);
  });

  test("keep the order of the API when chances are equal", async () => {
    const equal = [[2, 0], [0, 2], [1, 1]].map(([home, away]) => ({ home: home!, away: away!, probability: 0.2 }));
    await open([{ ...DIXON_COLES, exact_scores: equal }], RESULTS);
    expect(listed()).toEqual(["2-0 20.0%", "0-2 20.0%", "1-1 20.0%"]);
    expect(text("Exact scores")).toContain("The 3 most likely scores");
  });

  test("have a table with the home goals in the rows and the away goals in the columns", async () => {
    await open([DC_SCORES], RESULTS);

    const numbers = cells().map((row) => row.map((cell) => cell.textContent));
    expect(numbers).toHaveLength(6);
    expect(numbers[0]).toEqual(["12.3%", "5.1%", "3.2%", "<0.1%", "<0.1%", "0.8%"]);
    expect(numbers[1]!.slice(0, 3)).toEqual(["8.1%", "14.1%", "6.1%"]);
    expect(numbers[2]!.slice(0, 3)).toEqual(["4.2%", "9.1%", "2.2%"]);
    expect(numbers[5]![0]).toBe("0.9%");

    const headers = (scope: string) =>
      [...table().querySelectorAll(`th[scope=${scope}]`)].map((header) => header.textContent);
    expect(headers("row")).toEqual([0, 1, 2, 3, 4, 5].map((goals) => `Home 7 ${goals}`));
    expect(headers("col")).toEqual([0, 1, 2, 3, 4, 5].map((goals) => `Away 7 ${goals}`));
    expect(table().querySelector("caption")!.textContent).toContain(
      "Rows: goals of Home 7. Columns: goals of Away 7.",
    );
  });

  test("outside the table are counted together, so nothing is hidden", async () => {
    await open([DC_SCORES], RESULTS);
    // 6-0 and 0-6, and 83 others with almost no chance.
    expect(text("Exact scores")).toContain("Other scores, with more than 5 goals for a team: 5.2%");
  });

  test("can go up to 20 goals, and still fit the same table", async () => {
    await open([{ ...DIXON_COLES, exact_scores: distribution([[1, 1, 0.1], [20, 19, 0.3]], 20) }], RESULTS);

    expect(listed()[0]).toBe("20-19 30.0%");
    expect(cells().map((row) => row.length)).toEqual([6, 6, 6, 6, 6, 6]);
    expect(text("Exact scores")).toContain("for a team: 30.4%");
  });

  test("that the API does not give are unknown, not impossible", async () => {
    await open([{ ...DIXON_COLES, exact_scores: [{ home: 1, away: 0, probability: 0.6 }] }], RESULTS);

    expect(cells()[1]!.map((cell) => cell.textContent)).toEqual(["60.0%", "–", "–", "–", "–", "–"]);
    expect(text("Exact scores")).not.toMatch(/\b0\.0%|Other scores/);
  });

  test("have the same colour for the same chance in every table", async () => {
    const chances = [0.12, 0.119, 0.08, 0.079, 0.04, 0.039, 0.01, 0.009, 0];
    const at = (place: number) => [Math.floor(place / 6), place % 6] as const;
    const scores = chances.map((probability, place) => ({ home: at(place)[0], away: at(place)[1], probability }));
    // The second model has only small chances, and must not get darker because of it.
    await open([{ ...DIXON_COLES, exact_scores: scores }, { ...POISSON, exact_scores: scores.slice(4) }], RESULTS);

    const colours = (table: number, from: number) =>
      chances.slice(from).map((_, place) => {
        const [row, column] = at(place + from);
        return cells(table)[row]![column]!.className.match(/bg-\S+/)?.[0];
      });
    const [b4, b3, b2, b1, none] = ["bg-blue-400", "bg-blue-300", "bg-blue-200", "bg-blue-100", "bg-slate-50"];
    expect(colours(0, 0)).toEqual([b4, b3, b3, b2, b2, b1, b1, none, none]);
    expect(colours(1, 4)).toEqual([b2, b1, b1, none, none]);
  });

  test("are called predictions, not results", async () => {
    await open([DC_SCORES], RESULTS);
    expect(text("Exact scores")).toContain("Predicted chances, not results. The goals of Home 7 come first.");
  });

  test.each([[null], [[]]])("are left out when no model gives them: %j", async (exact_scores) => {
    await open([{ ...DIXON_COLES, exact_scores }, ELO], RESULTS);
    expect(screen.queryByRole("region", { name: "Exact scores" })).toBeNull();
  });

  test("have a verdict, and say how 0-0 and 1-1 were predicted", async () => {
    await open([DC_SCORES, PO_SCORES, ELO], RESULTS);

    expect(verdict("Exact scores")).toBe(
      "Better than the base rate. No clear difference between Dixon-Coles and Poisson.",
    );
    const oneOne = "1-1 was predicted less often than it happened (11.1% against 13.6%).";
    expect([...lowScores()!.children].map((item) => item.textContent)).toEqual([
      `Dixon-Coles: 0-0 was predicted more often than it happened (7.2% against 5.2%). ${oneOne}`,
      `Poisson: 0-0 was predicted more often than it happened (7.0% against 5.2%). ${oneOne}`,
    ]);
  });

  test("say what the saved numbers say, also when a new model is different", async () => {
    const low = { "0-0": { predicted: 0.04, observed: 0.052 }, "1-1": { predicted: 0.13601, observed: 0.13599 } };
    await open([DC_SCORES], [...PERFORMANCE, saved("dixon-coles", low, [compare(REFERENCE, "worse")])]);

    // On 1X2 it is better.
    expect(verdict("Exact scores")).toBe("Worse than the base rate.");
    expect(lowScores()!.textContent).toBe(
      "Dixon-Coles: 0-0 was predicted less often than it happened (4.0% against 5.2%). " +
        "1-1 was predicted as often as it happened (13.6%).",
    );
  });

  test("never use the results of another version", async () => {
    await open([{ ...DC_SCORES, version: "2.0.0" }, PO_SCORES], RESULTS);

    expect(verdict("Exact scores")).toContain("Dixon-Coles: No saved verdict for this version.");
    expect(lowScores()!.textContent).toMatch(/^Poisson: /);
  });

  test.each([
    ["nothing", undefined],
    ["null", null],
    ["a text", "none"],
    ["empty scores", { "0-0": null, "1-1": {} }],
    ["texts instead of numbers", { "0-0": { predicted: "0.07", observed: "0.05" } }],
  ])("have no sentence about low scores when %s is saved", async (_name, low) => {
    await open([DC_SCORES], [...PERFORMANCE, saved("dixon-coles", low, [compare(REFERENCE, "better")])]);

    expect(lowScores()).toBeNull();
    expect(verdict("Exact scores")).toBe("Better than the base rate.");
    expect(listed()).toHaveLength(10);
  });

  test("stay visible without the verdicts, and do not look proven", async () => {
    const usual = backend({ predictions: [DC_SCORES] }, RESULTS);
    fetch = simulateFetch((signal, url) =>
      url.includes("performance")
        ? Promise.resolve(answerError(503, "database_unavailable", "No database"))
        : usual(url, { signal }),
    );
    show();
    await settled();

    expect(alerts()).toHaveLength(1);
    expect(listed()[0]).toBe("1-1 14.1%");
    expect(region("Exact scores").getByText("The verdict could not be read.")).toBeTruthy();
    expect(lowScores()).toBeNull();
  });
});

describe("the state of the predictions", () => {
  test("names the models with their versions once, when they share the facts", async () => {
    await open();

    expect(titles()).toEqual(["Current"]);
    expect(boxes().getByText("Dixon-Coles 1.1.0, Poisson 1.1.0 and Elo 1.1.0")).toBeTruthy();
    expect(facts()).toEqual({
      Made: formatMoment("2030-09-10T06:00:00Z"),
      "Results known on": formatMoment("2030-09-10T05:00:00Z"),
      "Latest result used": "8 Sept 2030",
      Confidence: "Normal",
    });
    expect(text("Predictions")).not.toMatch(/warning|not current|up to date/i);
  });

  test.each([
    ["outdated", ["missing_results"], ["Some earlier matches still have no result."]],
    [
      "superseded",
      ["results_changed", "conflicting_results", "no_recent_import"],
      [
        "Results were added or corrected after the prediction was made.",
        "Some results are in conflict, so they are not used.",
        "No data was imported recently.",
      ],
    ],
  ] as const)("%s is never shown as current", async (state, state_reasons, reasons) => {
    await open([
      { ...DIXON_COLES, state, state_reasons: [...state_reasons], confidence: "reduced" },
    ]);

    expect(titles()).toEqual(["Warning: Not current"]);
    for (const reason of reasons) expect(text("Predictions")).toContain(reason);
    expect(text("Predictions")).toContain("Do not treat this prediction as up to date.");
    expect(facts()).toMatchObject({
      "Latest result used": "8 Sept 2030",
      Confidence: "Reduced",
      "Confidence when it was made": "Normal",
    });
  });

  test.each([
    ["match_started", "made before the scheduled kick-off, and can no longer change"],
    ["match_postponed", "The match was postponed."],
    ["match_cancelled", "The match was cancelled."],
  ] as const)("closed by %s shows the confidence from before the match", async (reason, sentence) => {
    await open([
      { ...DIXON_COLES, state: "closed", state_reasons: [reason], confidence: "reduced" },
    ]);

    expect(titles()).toEqual(["Made before the match"]);
    expect(text("Predictions")).toContain(sentence);
    expect(facts()["Confidence when it was made"]).toBe("Normal");
    // The present one is always reduced after the kick-off, which would mislead.
    expect(facts()).not.toHaveProperty("Confidence");
    expect(text("Predictions")).not.toMatch(/has started|up to date/);
  });

  test("is separate for a model with other facts", async () => {
    await open([
      DIXON_COLES,
      POISSON,
      { ...ELO, state: "superseded", state_reasons: ["results_changed"], confidence: "reduced" },
    ]);

    expect(titles()).toEqual(["Current", "Warning: Not current"]);
    expect(boxes().getByText("Dixon-Coles 1.1.0 and Poisson 1.1.0")).toBeTruthy();
    expect(boxes().getByText("Elo 1.1.0")).toBeTruthy();
  });

  test.each<[string, Partial<Prediction>]>([
    ["state", { state: "outdated" }],
    ["generation", { generated_at: "2030-09-11T06:00:00Z" }],
    ["data", { data_cutoff_at: "2030-09-09T06:00:00Z" }],
    ["earlier confidence", { confidence_when_generated: "reduced" }],
    ["latest result", { inputs: { ...ELO.inputs, latest_result_at: null } }],
  ])("is separate when only the %s differs", async (_name, other) => {
    await open([DIXON_COLES, { ...ELO, ...other }]);
    expect(titles()).toHaveLength(2);
  });

  test("says when no result was known", async () => {
    await open([{ ...ELO, inputs: { ...ELO.inputs, latest_result_at: null } }]);
    expect(facts()["Latest result used"]).toBe("None");
  });

  test("shows each saved warning once, without its code, and names the models it is about", async () => {
    const cold = "cold_start: the home team has 5 league matches in the last 365 days, fewer than 8";
    await open([
      { ...DIXON_COLES, warnings: [cold, "low_score_correction_limited: rho -0.200 is not valid here"] },
      { ...POISSON, warnings: [cold, "Without a code"] },
      { ...ELO, warnings: [cold] },
    ]);

    const list = boxes().getByText("Warnings when it was made").nextElementSibling!;
    expect([...list.children].map((item) => item.textContent)).toEqual([
      "The home team has 5 league matches in the last 365 days, fewer than 8.",
      "Dixon-Coles: Rho -0.200 is not valid here.",
      "Poisson: Without a code.",
    ]);
  });
});

describe("the verdicts", () => {
  test("say for every market what the saved results say", async () => {
    await open();

    expect(verdict("1X2")).toBe(
      "Better than the base rate. No clear difference between Dixon-Coles, Poisson and Elo.",
    );
    const others = [...LINES.map((line) => `Over/Under ${line} goals`), "Both teams to score"];
    for (const market of others) {
      expect(verdict(market)).toBe(
        "No clear advantage over the base rate. No clear difference between Dixon-Coles and Poisson.",
      );
    }
    // The expected goals are not a market, and have no saved verdict.
    expect(region("Expected goals").queryByText("On past seasons:")).toBeNull();
  });

  test("come only from the seasons that were not used to choose the settings", async () => {
    await open();
    expect(requests("performance")).toEqual(["/api/v1/models/performance?split=holdout"]);
    expect(text("Predictions")).toContain("past seasons that were not used to choose their settings");
  });

  test("show the size of the difference, with its interval, matches and period", async () => {
    await open();

    const details = region("1X2").getByText("Size of the difference").parentElement!;
    const lines = [...details.querySelectorAll("li")].map((line) => line.textContent);
    expect(lines).toHaveLength(3);
    expect(lines[0]).toBe(
      "Dixon-Coles: -0.0794, from -0.0976 to +0.0018. 1520 matches, 15 Aug 2028 to 24 May 2030.",
    );
    expect(details.textContent).toContain("Negative is better");
  });

  test("of another version are never used", async () => {
    await open([{ ...DIXON_COLES, version: "2.0.0" }, POISSON]);

    expect(verdict("1X2")).toBe(
      "Dixon-Coles: No saved verdict for this version. Poisson: Better than the base rate.",
    );
    const details = region("1X2").getByText("Size of the difference").parentElement!;
    expect(details.querySelectorAll("li")).toHaveLength(1);
  });

  test("compare only with the versions that are shown and with the base rate of today", async () => {
    await open([DIXON_COLES, POISSON], [
      result("dixon-coles", "1x2", [
        compare(["poisson", "1.0.0"], "better"),
        compare([REFERENCE[0], "0.9.0"], "worse"),
        compare(PO),
        compare(REFERENCE, "better"),
      ]),
      result("poisson", "1x2", [compare(DC), compare(REFERENCE, "better")]),
      BASE,
    ]);
    expect(verdict("1X2")).toBe(
      "Better than the base rate. No clear difference between Dixon-Coles and Poisson.",
    );
  });

  test("of an earlier version belong to the prediction it made", async () => {
    await open(
      [{ ...ELO, version: "1.0.0" }],
      [...PERFORMANCE, result("elo", "1x2", [compare(REFERENCE, "worse")], "1.0.0", "earlier_version")],
    );
    expect(verdict("1X2")).toBe("Worse than the base rate.");
  });

  test("that are not saved are missing, not good", async () => {
    await open(ALL, []);

    expect(verdict("1X2")).toBe("No saved verdict for this version.");
    expect(text("Predictions")).not.toContain("Size of the difference");
  });

  test("differ between models when the results differ", async () => {
    await open(ALL, [
      result("dixon-coles", "1x2", [compare(PO, "better"), compare(EL, "worse"), compare(REFERENCE, "better")]),
      result("poisson", "1x2", [compare(EL), compare(REFERENCE, "worse")]),
      result("elo", "1x2", [compare(REFERENCE)]),
      BASE,
    ]);

    expect(verdict("1X2")).toBe(
      "Dixon-Coles: Better than the base rate. Poisson: Worse than the base rate. " +
        "Elo: No clear advantage over the base rate. Dixon-Coles was better than Poisson. " +
        "Elo was better than Dixon-Coles. No clear difference between Poisson and Elo.",
    );
  });

  test("of a retired model use its code as a name", async () => {
    await open([inventedPrediction("old-model")]);
    expect(probabilities("1X2")[0]![0]).toBe("old-model");
  });
});

describe("while something is missing", () => {
  test.each([
    ["not_generated", "No prediction has been made for this match yet."],
    [
      "not_generated_before_kickoff",
      "No prediction was made before the scheduled kick-off of this match.",
    ],
    [null, "No prediction is saved for this match."],
  ] as const)("%s has its own message, and no verdict is read", async (missing_reason, message) => {
    await open({ predictions: [], missing_reason });

    expect(text("Predictions")).toBe(`Predictions${message}`);
    expect(requests("performance")).toEqual([]);
  });

  /** The usual answers, except where the test decides something else. */
  function simulateExcept(special: (url: string, signal: AbortSignal) => Promise<Response> | null) {
    const usual = backend({ predictions: ALL });
    fetch = simulateFetch((signal, url) => special(url, signal) ?? usual(url, { signal }));
    show();
  }
  const failure = () => Promise.resolve(answerError(503, "database_unavailable", "No database"));

  test("the page says that the predictions are loading, and is already long enough", async () => {
    simulateExcept((url, signal) => (url.includes("/predictions/") ? noAnswerYet(signal) : null));

    const loading = await screen.findByText("Loading the predictions…");
    expect(loading.getAttribute("role")).toBe("status");
    // jsdom has no layout. That "Back" returns to the right place was checked in a real browser.
    expect(screen.getByRole("region", { name: "Predictions" }).className).toContain("min-h-[");
    expect(requests("performance")).toEqual([]);
  });

  test("the reserved height goes away with the answer", async () => {
    await open();
    expect(screen.getByRole("region", { name: "Predictions" }).className).not.toContain("min-h-[");
  });

  test("predictions that cannot be read keep the rest of the page, and can be read again", async () => {
    let isBroken = true;
    simulateExcept((url) => (url.includes("/predictions/") && isBroken ? failure() : null));
    await settled();

    expect(alerts()).toHaveLength(1);
    expect(region("Predictions").getByRole("alert")).toBeTruthy();
    expect(screen.getByRole("region", { name: "Form of Home 7" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "Data sources" })).toBeTruthy();
    expect(requests("performance")).toEqual([]);

    isBroken = false;
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Try again" })));
    await settled();
    expect(alerts()).toEqual([]);
    expect(probabilities("1X2")).toHaveLength(3);
  });

  test("the probabilities are visible while the verdicts are loading", async () => {
    simulateExcept((url, signal) => (url.includes("performance") ? noAnswerYet(signal) : null));

    expect(await screen.findByText("Loading the verdicts…")).toBeTruthy();
    expect(probabilities("1X2")).toHaveLength(3);
    expect(screen.queryByText("On past seasons:")).toBeNull();
  });

  test("verdicts that cannot be read give one error, and no market looks proven", async () => {
    let isBroken = true;
    simulateExcept((url) => (url.includes("performance") && isBroken ? failure() : null));
    await settled();

    expect(alerts()).toHaveLength(1);
    expect(probabilities("1X2")).toHaveLength(3);
    expect(region("Predictions").getAllByText("The verdict could not be read.")).toHaveLength(6);

    isBroken = false;
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Try again" })));
    await settled();
    expect(alerts()).toEqual([]);
    expect(verdict("1X2")).toContain("Better than the base rate.");
  });
});
