import { Link } from "react-router";

import type { ApiData } from "../api/client";
import { formatKickoff } from "../dates";
import { leagueName, useLeagues } from "../leagues";

type Fixture = ApiData<"/api/v1/fixtures">["items"][number];

export function FixtureList({ fixtures }: { fixtures: Fixture[] }) {
  const leagues = useLeagues();

  function describe({ league, season, matchday }: Fixture): string {
    const parts = [leagueName(leagues, league), season];
    if (matchday !== null) parts.push(`Matchday ${matchday}`);
    return parts.join(" · ");
  }

  return (
    <ul className="divide-y divide-slate-200 border-y border-slate-200">
      {fixtures.map((match) => (
        <li
          key={match.id}
          className="relative py-3 hover:bg-white sm:grid sm:grid-cols-[15rem_1fr] sm:items-baseline sm:gap-x-4 lg:grid-cols-[15rem_1fr_18rem]"
        >
          <p className="text-sm text-slate-600">{formatKickoff(match)}</p>
          {/* The link covers the whole row, which is easier to touch. */}
          <Link
            to={`/matches/${match.id}`}
            className="font-medium underline decoration-slate-300 after:absolute after:inset-0"
          >
            {match.home_team.name} v {match.away_team.name}
          </Link>
          <p className="text-sm text-slate-600 sm:col-start-2 lg:col-start-3 lg:text-right">{describe(match)}</p>
        </li>
      ))}
    </ul>
  );
}
