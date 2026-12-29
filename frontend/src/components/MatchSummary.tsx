import type { ApiData } from "../api/client";
import { formatKickoff } from "../dates";
import { describeCompetition, useLeagues } from "../leagues";

export type Match = ApiData<"/api/v1/matches/{match_id}">;

// Only what the API says. It has no state for a match in progress, so none is shown.
const STATES: Record<Match["status"], string> = {
  upcoming: "Upcoming",
  awaiting_result: "Awaiting result — no result has been reported yet",
  finished: "Finished",
  postponed: "Postponed",
  cancelled: "Cancelled",
};

const RESULT_CHECKS: Record<Match["validation_status"], string> = {
  verified: "Verified result",
  conflict: "Disputed result: the reports contradict each other",
  pending: "The result is not verified",
  rejected: "The result was not accepted",
};

/** Who plays, when, the state of the match and its score, if one was reported. */
export function MatchSummary({ match }: { match: Match }) {
  const leagues = useLeagues();
  const { home_team, away_team, score } = match;
  const facts = [
    ["Kick-off", formatKickoff(match)],
    ["State", STATES[match.status]],
    // Without a score there is nothing to check.
    ...(score ? [["Result", RESULT_CHECKS[match.validation_status]]] : []),
  ];

  return (
    <section
      aria-label="Match"
      className="rounded-md border border-slate-200 bg-white px-4 py-5"
    >
      <p className="text-center text-sm text-slate-600">{describeCompetition(leagues, match)}</p>
      <h2 className="mt-3 grid grid-cols-[1fr_auto_1fr] items-center gap-x-3 text-lg font-semibold sm:gap-x-6 sm:text-xl">
        <span className="min-w-0 text-right break-words">{home_team.name}</span>{" "}
        {score ? (
          <span className="text-3xl whitespace-nowrap tabular-nums">{score.home}-{score.away}</span>
        ) : (
          <span className="font-normal text-slate-600">v</span>
        )}{" "}
        <span className="min-w-0 break-words">{away_team.name}</span>
      </h2>
      {score && <p className="mt-1 text-center text-sm text-slate-600">Goals after 90 minutes</p>}
      <dl className="mt-5 grid gap-x-4 gap-y-1 border-t border-slate-200 pt-4 sm:grid-cols-[6rem_1fr]">
        {facts.map(([name, value]) => (
          <div key={name} className="sm:contents">
            <dt className="text-sm text-slate-600 sm:text-base">{name}</dt>
            <dd className="mb-2 font-medium sm:mb-0">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-sm text-slate-600">Times are in your time zone.</p>
    </section>
  );
}
