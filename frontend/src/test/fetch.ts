import { vi } from "vitest";

import type { components } from "../api/schema";

/** Replaces the network. Every answer in the tests is simulated. */
export function simulateFetch(answer: (signal: AbortSignal, url: string) => Promise<Response>) {
  const fetch = vi.fn((url: string, options: { signal: AbortSignal }) =>
    answer(options.signal, url),
  );
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

/** Like a real request: it waits, and fails only when it is cancelled. */
export function noAnswerYet(signal: AbortSignal): Promise<Response> {
  return new Promise((_resolve, reject) => {
    signal.addEventListener("abort", () => reject(signal.reason));
  });
}

type Schemas = components["schemas"];

/** A league that does not exist, with data that is up to date unless the test says otherwise. */
export function inventedLeague(
  name: string,
  freshness: Partial<Schemas["Freshness"]> = {},
): Schemas["LeagueItem"] {
  return {
    code: name.toLowerCase().replaceAll(" ", "-"),
    name,
    country: "Nowhere",
    freshness: {
      status: "current",
      reasons: [],
      latest_result_at: "2030-03-02T15:00:00Z",
      missing_results: 0,
      imports: [{ provider: "invented", last_import_at: "2030-03-03T08:00:00Z" }],
      ...freshness,
    },
  };
}

type Fixture = Schemas["FixtureItem"];

/** A match that does not exist, between two teams that do not exist. */
export function inventedFixture(id: number, fixture: Partial<Fixture> = {}): Fixture {
  return {
    id,
    league: "invented-league",
    season: "2030/31",
    matchday: 4,
    kickoff_at: "2030-09-14T15:00:00Z",
    kickoff_confirmed: true,
    home_team: { id: 2 * id, name: `Home ${id}` },
    away_team: { id: 2 * id + 1, name: `Away ${id}` },
    ...fixture,
  };
}

type Match = Schemas["MatchDetail"];

/** A match that does not exist, not played yet unless the test says otherwise. */
export function inventedMatch(id: number, match: Partial<Match> = {}): Match {
  return {
    ...inventedFixture(id),
    status: "upcoming",
    score: null,
    validation_status: "pending",
    provider: "invented",
    differences: [],
    sources: [],
    ...match,
  };
}

type Form = Schemas["TeamFormAnswer"];

export const NO_MATCHES: Schemas["FormSummary"] = {
  matches: 0,
  wins: 0,
  draws: 0,
  losses: 0,
  average_points: null,
  average_goals_for: null,
  average_goals_against: null,
  average_goal_difference: null,
};

/** A team without any known match, unless the test says otherwise. */
export function inventedForm(team: Schemas["TeamName"], form: Partial<Form> = {}): Form {
  return {
    team,
    before: "2030-09-01T12:00:00Z",
    overall: NO_MATCHES,
    home: NO_MATCHES,
    away: NO_MATCHES,
    recent_matches: [],
    relevant_matches: 0,
    cold_start: true,
    missing_results: 0,
    ...form,
  };
}

type Prediction = Schemas["PredictionDetail"];

/** A current prediction of a model without goals, unless the test says otherwise. */
export function inventedPrediction(model: string, prediction: Partial<Prediction> = {}): Prediction {
  return {
    model,
    version: "1.1.0",
    generated_at: "2030-09-10T06:00:00Z",
    data_cutoff_at: "2030-09-10T05:00:00Z",
    state: "current",
    state_reasons: [],
    confidence: "normal",
    outcome: { home: 0.5, draw: 0.3, away: 0.2 },
    expected_goals: null,
    most_likely_score: null,
    over_under: null,
    both_teams_to_score: null,
    exact_scores: null,
    confidence_when_generated: "normal",
    inputs: {
      fingerprint: "invented",
      results: 100,
      latest_result_at: "2030-09-08T19:00:00Z",
      missing_results: 0,
      conflicting_results: 0,
    },
    warnings: [],
    diagnostics: {},
    ...prediction,
  };
}

type MatchPredictions = Omit<Schemas["MatchPredictions"], "match">;

/** An error in the usual form of the API. */
export function answerError(status: number, code: string, message: string): Response {
  const body: Schemas["ErrorResponse"] = { error: { code, message, details: [] } };
  return Response.json(body, { status });
}

function inventedSeason(league: string, startYear: number): Schemas["SeasonItem"] {
  return {
    league,
    label: `${startYear}/${(startYear + 1) % 100}`,
    start_year: startYear,
    start_date: `${startYear}-08-10`,
    end_date: `${startYear + 1}-05-25`,
    is_current: startYear === 2030,
  };
}

/** Filters and pages like the real API. */
function answerFixtures(fixtures: Fixture[], query: URLSearchParams): Schemas["Page_FixtureItem_"] {
  const [league, season] = [query.get("league"), query.get("season")];
  const found = fixtures.filter(
    (match) =>
      (league === null || match.league === league) &&
      (season === null || match.season.startsWith(season)),
  );
  const [limit, offset] = [Number(query.get("limit")), Number(query.get("offset"))];
  return { items: found.slice(offset, offset + limit), total: found.length, limit, offset };
}

/** The two addresses that the application reads once, when it opens. */
export const READ_AT_START = ["/api/v1/health", "/api/v1/leagues"];

/** A backend that works. It answers only these addresses. */
export function simulateBackend(
  leagues = [inventedLeague("Invented League")],
  fixtures: Fixture[] = [],
  matches: Match[] = [],
  forms: Form[] = [],
  predictions: Partial<MatchPredictions> = {},
  performance: Schemas["PerformanceItem"][] = [],
) {
  const health: Schemas["HealthResponse"] = { status: "ok", database: "ok" };
  return simulateFetch(async (_signal, url) => {
    const { pathname, searchParams } = new URL(url, "http://localhost");
    if (url === "/api/v1/health") return Response.json(health);
    if (url === "/api/v1/leagues") return Response.json(leagues);
    if (pathname === "/api/v1/fixtures") {
      return Response.json(answerFixtures(fixtures, searchParams));
    }
    if (url === "/api/v1/seasons") {
      const years = [2030, 2029];
      return Response.json(
        years.flatMap((year) => leagues.map((league) => inventedSeason(league.code, year))),
      );
    }
    const matchId = /^\/api\/v1\/matches\/(\d+)$/.exec(url)?.[1];
    if (matchId) {
      const match = matches.find(({ id }) => id === Number(matchId));
      return match
        ? Response.json(match)
        : answerError(404, "match_not_found", `There is no match with the ID ${matchId}`);
    }
    const predictedId = /^\/api\/v1\/predictions\/(\d+)$/.exec(url)?.[1];
    if (predictedId) {
      const answer: Schemas["MatchPredictions"] = {
        match: inventedFixture(Number(predictedId)),
        status: "upcoming",
        predictions: [],
        missing_reason: predictions.predictions?.length ? null : "not_generated",
        ...predictions,
      };
      return Response.json(answer);
    }
    if (pathname === "/api/v1/models/performance") return Response.json(performance);
    const teamId = /^\/api\/v1\/teams\/(\d+)\/form$/.exec(pathname)?.[1];
    if (teamId) {
      const form = forms.find(({ team }) => team.id === Number(teamId));
      return Response.json(form ?? inventedForm({ id: Number(teamId), name: `Team ${teamId}` }));
    }
    throw new Error(`No simulated answer for ${url}`);
  });
}
