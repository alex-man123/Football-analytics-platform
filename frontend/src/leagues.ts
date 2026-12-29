import { useOutletContext } from "react-router";

import type { ApiData } from "./api/client";
import type { RequestState } from "./api/useApi";

/** The layout reads the leagues once, for the warning about old data and for every page. */
export type LeaguesState = RequestState<ApiData<"/api/v1/leagues">>;

export function useLeagues(): LeaguesState {
  return useOutletContext<LeaguesState>();
}

/** The code is shown as long as the name is not known. */
export function leagueName(leagues: LeaguesState, code: string): string {
  const known = leagues.kind === "loaded" ? leagues.data : [];
  return known.find((league) => league.code === code)?.name ?? code;
}

type InCompetition = Pick<
  ApiData<"/api/v1/fixtures">["items"][number],
  "league" | "season" | "matchday"
>;

/** Such as "Premier League · 2026/27 · Matchday 5". */
export function describeCompetition(leagues: LeaguesState, match: InCompetition): string {
  const parts = [leagueName(leagues, match.league), match.season];
  if (match.matchday !== null) parts.push(`Matchday ${match.matchday}`);
  return parts.join(" · ");
}
