import { useRef } from "react";
import { Link } from "react-router";

import type { ApiData } from "../api/client";
import { useApi, type RequestState } from "../api/useApi";
import { formatKickoff, formatMoment } from "../dates";
import { EmptyState } from "./EmptyState";
import type { Match } from "./MatchSummary";
import { RequestContent } from "./RequestContent";

type Form = ApiData<"/api/v1/teams/{team_id}/form">;
type Summary = Form["overall"];

/**
 * The moment of the form for each state.
 *
 * "kickoff" keeps out all later results. A match that was not played yet uses the present:
 * the API counts the history of the last year before the moment, so a kick-off that is
 * months away would make every team look new.
 */
const MOMENTS: Record<Match["status"], "now" | "kickoff"> = {
  upcoming: "now",
  postponed: "now",
  finished: "kickoff",
  awaiting_result: "kickoff",
  cancelled: "kickoff",
};

const OUTCOMES: Record<Form["recent_matches"][number]["outcome"], { text: string; colours: string }> = {
  win: { text: "Win", colours: "bg-emerald-100 text-emerald-900" },
  draw: { text: "Draw", colours: "bg-slate-200 text-slate-900" },
  loss: { text: "Loss", colours: "bg-red-100 text-red-900" },
};

function average(value: number | null): string {
  return value === null ? "No data" : value.toFixed(2);
}

const ROWS: [name: string, read: (summary: Summary) => number | string][] = [
  ["Matches", (summary) => summary.matches],
  ["Wins", (summary) => summary.wins],
  ["Draws", (summary) => summary.draws],
  ["Losses", (summary) => summary.losses],
  ["Points per match", (summary) => average(summary.average_points)],
  ["Goals scored per match", (summary) => average(summary.average_goals_for)],
  ["Goals conceded per match", (summary) => average(summary.average_goals_against)],
  ["Goal difference per match", (summary) => average(summary.average_goal_difference)],
];

function FormTable({ form }: { form: Form }) {
  return (
    <table className="mt-4 w-full text-sm">
      <caption className="pb-1 text-left text-slate-600">
        Each column has its own latest matches, so Home and Away can go further back than All.
      </caption>
      <thead>
        <tr className="border-b border-slate-300 text-right">
          <td />
          {["All", "Home", "Away"].map((name) => (
            <th key={name} scope="col" className="py-1 pl-3 font-medium">{name}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {ROWS.map(([name, read]) => (
          <tr key={name} className="border-b border-slate-200 text-right tabular-nums">
            <th scope="row" className="py-1 text-left font-normal">{name}</th>
            <td className="py-1 pl-3">{read(form.overall)}</td>
            <td className="py-1 pl-3">{read(form.home)}</td>
            <td className="py-1 pl-3">{read(form.away)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RecentMatches({ matches }: { matches: Form["recent_matches"] }) {
  return (
    <>
      <p className="mt-3 text-sm text-slate-600">Latest matches, newest first. The goals of this team come first.</p>
      <ol className="mt-1 divide-y divide-slate-200 border-y border-slate-200">
        {matches.map((match) => {
          const { text, colours } = OUTCOMES[match.outcome];
          return (
            <li key={match.match_id} className="relative flex items-baseline gap-3 py-2 hover:bg-slate-50">
              <span className={`w-12 shrink-0 rounded px-1 text-center text-sm font-medium ${colours}`}>{text}</span>{" "}
              <span className="shrink-0 font-medium tabular-nums">{match.goals_for}-{match.goals_against}</span>{" "}
              <div className="min-w-0">
                {match.venue === "home" ? "Home" : "Away"} v{" "}
                {/* The link covers the whole row, which is easier to touch. */}
                <Link
                  to={`/matches/${match.match_id}`}
                  className="underline decoration-slate-300 after:absolute after:inset-0"
                >
                  {match.opponent.name}
                </Link>
                <p className="text-sm text-slate-600">{formatKickoff(match)}</p>
              </div>
            </li>
          );
        })}
      </ol>
    </>
  );
}

function FormWarnings({ form }: { form: Form }) {
  const { missing_results: missing, relevant_matches: known } = form;
  const warnings: string[] = [];
  if (missing > 0) {
    warnings.push(
      `${missing} ${missing === 1 ? "result" : "results"} of this team ${missing === 1 ? "is" : "are"} ` +
        "overdue or in conflict, so this form is not complete.",
    );
  }
  // Without any match, the page already says that nothing is known.
  if (form.cold_start && form.overall.matches > 0) {
    warnings.push(
      `Little recent history: ${known} known ${known === 1 ? "match" : "matches"} in the year ` +
        "before this moment. The form says little about this team.",
    );
  }
  if (warnings.length === 0) return null;
  return (
    <ul className="mt-3 border-l-4 border-amber-600 bg-amber-50 px-3 py-2">
      {warnings.map((text) => <li key={text}>Warning: {text}</li>)}
    </ul>
  );
}

function FormDetails({ form, isCurrent }: { form: Form; isCurrent: boolean }) {
  return (
    <>
      {isCurrent && (
        <p className="text-sm text-slate-600">Results known on {formatMoment(form.before)}</p>
      )}
      <FormWarnings form={form} />
      {form.overall.matches === 0 ? (
        <EmptyState>No earlier result of this team is known.</EmptyState>
      ) : (
        <>
          <RecentMatches matches={form.recent_matches} />
          <FormTable form={form} />
        </>
      )}
    </>
  );
}

// About the height of a form, and of both. "Back" returns to the earlier scroll position before
// the answers arrive, so the page must already be long enough.
const ROOM_FOR_ONE = "min-h-[52rem] md:min-h-[45rem]";
const ROOM_FOR_BOTH = "min-h-[112rem] md:min-h-[52rem]";

/** Both teams together while neither has an answer to show: one problem, one message. */
function findSharedState(
  home: RequestState<Form>,
  away: RequestState<Form>,
): RequestState<never> | null {
  if (home.kind === "loading" && away.kind === "loading") return home;
  if (home.kind === "failed" && away.kind === "failed") {
    const retry = () => {
      home.retry();
      away.retry();
    };
    return { ...home, retry };
  }
  return null;
}

/** The latest results of both teams. All numbers come from the API. */
export function TeamForms({ match }: { match: Match }) {
  const section = useRef<HTMLElement>(null);
  const isCurrent = MOMENTS[match.status] === "now";
  const query = { before: isCurrent ? null : match.kickoff_at };
  const home = useApi("/api/v1/teams/{team_id}/form", { path: { team_id: match.home_team.id }, query });
  const away = useApi("/api/v1/teams/{team_id}/form", { path: { team_id: match.away_team.id }, query });

  let shared = findSharedState(home, away);
  if (shared?.kind === "failed") {
    const { retry } = shared;
    shared = {
      ...shared,
      retry: () => {
        // The shared message makes room for the two teams, so the focus stays on the section.
        section.current?.focus();
        retry();
      },
    };
  }

  return (
    <section
      ref={section}
      tabIndex={-1}
      aria-label="Team form"
      className={`mt-10 ${shared?.kind === "loading" ? ROOM_FOR_BOTH : ""}`}
    >
      <h2 className="text-xl font-semibold">Team form</h2>
      <p className="mt-1 text-slate-600">
        {isCurrent
          ? "Current form, from the results known now."
          : `Form before the scheduled kick-off of this match: ${formatKickoff(match)}. Later results are not included.`}
      </p>
      {shared ? (
        <RequestContent state={shared} loadingText="Loading the form of both teams…">
          {() => null}
        </RequestContent>
      ) : (
        <div className="mt-4 grid items-start gap-6 md:grid-cols-2">
          {([[match.home_team, home], [match.away_team, away]] as const).map(([team, state]) => (
            <section
              key={team.id}
              aria-label={`Form of ${team.name}`}
              className={`min-w-0 rounded-md border border-slate-200 bg-white p-4 ${state.kind === "loading" ? ROOM_FOR_ONE : ""}`}
            >
              <h3 className="text-lg font-medium">{team.name}</h3>
              <RequestContent state={state} loadingText={`Loading the form of ${team.name}…`}>
                {(form) => <FormDetails form={form} isCurrent={isCurrent} />}
              </RequestContent>
            </section>
          ))}
        </div>
      )}
    </section>
  );
}
