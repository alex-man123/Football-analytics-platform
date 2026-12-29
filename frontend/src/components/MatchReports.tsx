import { formatKickoff, formatMoment } from "../dates";
import type { Match } from "./MatchSummary";

type Difference = Match["differences"][number];
type Source = Match["sources"][number];

const FIELDS: Record<string, string> = {
  score: "Score",
  status: "Status",
  kickoff_at: "Kick-off",
};

const STATUSES: Record<NonNullable<Source["status"]>, string> = {
  scheduled: "Scheduled",
  finished: "Finished",
  postponed: "Postponed",
  cancelled: "Cancelled",
};

/** The API sends every value of a difference as text. Unknown text is shown as it is. */
function describeValue(field: string, value: string): string {
  if (field === "status") return (STATUSES as Record<string, string>)[value] ?? value;
  if (field === "kickoff_at" && !Number.isNaN(Date.parse(value))) {
    // Only a date means that this provider did not confirm the time.
    return formatKickoff({ kickoff_at: value, kickoff_confirmed: value.includes("T") });
  }
  return value;
}

function DifferenceItem({ difference }: { difference: Difference }) {
  const { field, problem, rule, chosen, reported } = difference;
  return (
    <li className="mt-4">
      <h3 className="font-medium">{FIELDS[field] ?? field}</h3>
      <p>{problem ? `${problem}.` : "This difference does not put the result in doubt."}</p>
      <ul className="mt-1 list-disc pl-5">
        {reported.map(({ provider, value }) => (
          <li key={`${provider} ${value}`}>
            {provider} reported: <span className="font-medium">{describeValue(field, value)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-1">
        Shown on this page: <span className="font-medium">{describeValue(field, chosen)}</span>
      </p>
      <p className="text-sm">Rule: {rule}.</p>
    </li>
  );
}

/**
 * What the providers reported differently. The backend finds the differences, decides which
 * ones are a conflict and chooses the values. Nothing is decided here.
 */
export function MatchDifferences({ match }: { match: Match }) {
  const isConflict = match.validation_status === "conflict";
  if (!isConflict && match.differences.length === 0) return null;

  const title = isConflict ? "Warning: the result is disputed" : "Differences between the reports";
  const colours = isConflict ? "border-amber-600 bg-amber-50" : "border-slate-400 bg-white";
  return (
    <section aria-label={title} className={`mt-6 border-l-4 px-4 py-3 ${colours}`}>
      <h2 className="font-semibold">{title}</h2>
      {isConflict && (
        <p className="mt-1">
          The reports contradict each other. The score is shown, but it is not confirmed, and the
          models do not use it.
        </p>
      )}
      <ul>
        {match.differences.map((difference) => (
          <DifferenceItem key={difference.field} difference={difference} />
        ))}
      </ul>
    </section>
  );
}

/** Without differences. The backend compares the reports only after a result was reported. */
function describeComparison({ score, sources }: Match): string {
  if (!score) return "The reports are compared after a result is reported.";
  if (new Set(sources.map((source) => source.provider)).size < 2) {
    return "Only one provider reported this match, so its result was not compared with another one.";
  }
  return "No conflict was found between the reports.";
}

function SourceItem({ source }: { source: Source }) {
  const values = [
    source.status ? STATUSES[source.status] : "No valid status",
    source.score ? `${source.score.home}-${source.score.away}` : "No score",
    source.kickoff_at
      ? formatKickoff({ kickoff_at: source.kickoff_at, kickoff_confirmed: source.kickoff_confirmed })
      : "No kick-off",
  ];
  return (
    <li className="py-3">
      <p>
        <span className="font-medium">{source.provider}</span>
        {!source.is_current && " · Earlier report, changed or removed since"}
      </p>
      <p>{values.join(" · ")}</p>
      <p className="text-sm text-slate-600">
        First seen {formatMoment(source.first_seen_at)}, last seen {formatMoment(source.last_seen_at)}
      </p>
    </li>
  );
}

/** Where the data comes from: every report, from the oldest to the newest. */
export function MatchSources({ match }: { match: Match }) {
  const { differences, sources, validation_status } = match;
  return (
    <section aria-label="Data sources" className="mt-10">
      <h2 className="text-xl font-semibold">Data sources</h2>
      {differences.length === 0 && validation_status !== "conflict" && (
        <p className="mt-1 text-slate-600">{describeComparison(match)}</p>
      )}
      {sources.length === 0 ? (
        <p className="mt-3 text-slate-600">No report is saved for this match.</p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-200 border-y border-slate-200">
          {sources.map((source, position) => (
            // The reports have no ID, and their order never changes.
            <SourceItem key={position} source={source} />
          ))}
        </ul>
      )}
    </section>
  );
}
