import type { Match } from "./MatchSummary";
import type { Prediction } from "./PredictionStatus";
import { formatPercent } from "./ProbabilityBar";

export type Scores = NonNullable<Prediction["exact_scores"]>;

const LISTED = 10;
// The API gives at least 0 to 10 goals for each team. More than 5 is rare, and does not fit a phone.
const MOST_GOALS = 5;

// Fixed limits, so the same colour means the same chance in every table and for every match.
const SHADES = [
  { from: 0.12, colour: "bg-blue-400" },
  { from: 0.08, colour: "bg-blue-300" },
  { from: 0.04, colour: "bg-blue-200" },
  { from: 0.01, colour: "bg-blue-100" },
  { from: 0, colour: "bg-slate-50" },
];

/** The exact scores of one model: the most likely ones in order, then a table by goals. */
export function ScoreHeatmap({ match, scores }: { match: Match; scores: Scores }) {
  const listed = scores.slice(0, LISTED);
  const goals = Array.from({ length: MOST_GOALS + 1 }, (_, count) => count);
  const others = scores.filter(({ home, away }) => home > MOST_GOALS || away > MOST_GOALS);
  const home = match.home_team.name;
  const away = match.away_team.name;

  return (
    <>
      <p className="mt-1 text-sm text-slate-600">The {listed.length} most likely scores, in order</p>
      <ol className="mt-1 grid auto-cols-fr grid-flow-col grid-rows-5 gap-x-6 text-sm tabular-nums">
        {listed.map((score) => (
          <li key={`${score.home}-${score.away}`} className="flex justify-between border-b border-slate-200 py-0.5">
            <span className="font-medium">{score.home}-{score.away}</span>{" "}
            <span>{formatPercent(score.probability)}</span>
          </li>
        ))}
      </ol>
      <table className="mt-4 w-full table-fixed border-separate border-spacing-0.5 text-center text-xs tabular-nums sm:text-sm">
        <caption className="pb-1 text-left text-sm text-slate-600">
          Rows: goals of {home}. Columns: goals of {away}. Darker means more likely.
        </caption>
        <thead>
          <tr>
            <td className="w-5" />
            {goals.map((count) => (
              <th key={count} scope="col" className="font-medium">
                <span className="sr-only">{away} </span>{count}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {goals.map((homeGoals) => (
            <tr key={homeGoals}>
              <th scope="row" className="font-medium">
                <span className="sr-only">{home} </span>{homeGoals}
              </th>
              {goals.map((awayGoals) => {
                const score = scores.find((item) => item.home === homeGoals && item.away === awayGoals);
                // A score that the API does not give is unknown, not impossible.
                if (!score) return <td key={awayGoals}>–</td>;
                const shade = SHADES.find(({ from }) => score.probability >= from);
                return (
                  <td key={awayGoals} className={`rounded-sm py-1.5 ${shade?.colour}`}>
                    {formatPercent(score.probability)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {others.length > 0 && (
        <p className="mt-1 text-sm text-slate-600">
          Other scores, with more than {MOST_GOALS} goals for a team:{" "}
          {formatPercent(others.reduce((sum, { probability }) => sum + probability, 0))}
        </p>
      )}
    </>
  );
}
