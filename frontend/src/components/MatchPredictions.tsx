import type { ReactNode } from "react";

import type { ApiData } from "../api/client";
import { useApi, type RequestState } from "../api/useApi";
import { findLowScores, modelName, type LowScore, type Performance } from "../models";
import { EmptyState } from "./EmptyState";
import type { Match } from "./MatchSummary";
import { PredictionStatus, type Prediction } from "./PredictionStatus";
import { formatPercent, ProbabilityBar, type Part } from "./ProbabilityBar";
import { ReliabilityNote } from "./ReliabilityNote";
import { RequestContent } from "./RequestContent";
import { ScoreHeatmap } from "./ScoreHeatmap";

type MissingReason = NonNullable<ApiData<"/api/v1/predictions/{match_id}">["missing_reason"]>;

const MISSING: Record<MissingReason, string> = {
  not_generated: "No prediction has been made for this match yet.",
  not_generated_before_kickoff: "No prediction was made before the scheduled kick-off of this match.",
};

// Checked for people who see colours differently. The middle of the three is neutral.
const BLUE = "bg-blue-600";
const NEUTRAL = "bg-slate-400";
const ORANGE = "bg-orange-700";

// About the height of the predictions, so that "Back" finds its earlier scroll position.
const ROOM_FOR_PREDICTIONS = "min-h-[312rem] md:min-h-[183rem]";

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="min-w-0 rounded-md border border-slate-200 bg-white p-4">
      <h3 className="text-lg font-medium">{title}</h3>
      {children}
    </section>
  );
}

interface MarketProps {
  title: string;
  /** The name of the market in the results on past seasons. */
  market: string;
  predictions: Prediction[];
  performance: RequestState<Performance>;
  /** Null for a model that does not cover this market. */
  read: (prediction: Prediction) => Part[] | null;
  children?: ReactNode;
}

/** The same market from every model that covers it, and how reliable it was. */
function Market({ title, market, predictions, performance, read, children }: MarketProps) {
  const covered = predictions.flatMap((prediction) => {
    const parts = read(prediction);
    return parts ? [{ prediction, parts }] : [];
  });
  if (covered.length === 0) return null;
  return (
    <Card title={title}>
      {children}
      <ul>
        {covered.map(({ prediction, parts }) => (
          <li key={prediction.model} className="mt-3">
            <p className="mb-1 font-medium">{modelName(prediction.model)}</p>
            <ProbabilityBar parts={parts} />
          </li>
        ))}
      </ul>
      <ReliabilityNote
        market={market}
        models={covered.map(({ prediction }) => prediction)}
        state={performance}
      />
    </Card>
  );
}

function ExpectedGoals({ match, predictions }: { match: Match; predictions: Prediction[] }) {
  return (
    <Card title="Expected goals">
      <table className="mt-3 w-full text-sm">
        <caption className="pb-1 text-left text-slate-600">
          The average number of goals that each model expects
        </caption>
        <thead>
          <tr className="border-b border-slate-300 text-right">
            <td />
            {[match.home_team, match.away_team].map((team) => (
              <th key={team.id} scope="col" className="py-1 pl-3 font-medium">{team.name}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {predictions.map(({ model, expected_goals: goals }) => (
            <tr key={model} className="border-b border-slate-200 text-right tabular-nums">
              <th scope="row" className="py-1 text-left font-normal">{modelName(model)}</th>
              {goals ? (
                <>
                  <td className="py-1 pl-3">{goals.home.toFixed(2)}</td>
                  <td className="py-1 pl-3">{goals.away.toFixed(2)}</td>
                </>
              ) : (
                <td colSpan={2} className="py-1 pl-3">Does not estimate goals</td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

/** Compares two saved numbers. Whether chance could explain the difference is not said. */
function LowScoreSentence({ score, predicted, observed }: LowScore) {
  const [expected, happened] = [formatPercent(predicted), formatPercent(observed)];
  const often = predicted > observed ? "more often than" : "less often than";
  return (
    <>
      {" "}
      <span className="whitespace-nowrap">{score}</span>{" "}
      {expected === happened
        ? `was predicted as often as it happened (${happened}).`
        : `was predicted ${often} it happened (${expected} against ${happened}).`}
    </>
  );
}

interface ExactScoresProps {
  match: Match;
  predictions: Prediction[];
  performance: RequestState<Performance>;
}

function ExactScores({ match, predictions, performance }: ExactScoresProps) {
  const covered = predictions.flatMap((prediction) =>
    prediction.exact_scores?.length ? [{ prediction, scores: prediction.exact_scores }] : [],
  );
  if (covered.length === 0) return null;
  const lowScores = covered.flatMap(({ prediction }) => {
    const found = performance.kind === "loaded" ? findLowScores(performance.data, prediction) : [];
    return found.length > 0 ? [{ model: prediction.model, found }] : [];
  });
  return (
    <div className="min-w-0 md:col-span-2">
      <Card title="Exact scores">
        <p className="text-sm text-slate-600">
          Predicted chances, not results. The goals of {match.home_team.name} come first.
        </p>
        <ul className="grid gap-x-10 md:grid-cols-2">
          {covered.map(({ prediction, scores }) => (
            <li key={prediction.model} className="mt-3 min-w-0">
              <p className="font-medium">{modelName(prediction.model)}</p>
              <ScoreHeatmap match={match} scores={scores} />
            </li>
          ))}
        </ul>
        <ReliabilityNote
          market="exact_score"
          models={covered.map(({ prediction }) => prediction)}
          state={performance}
        />
        {lowScores.length > 0 && (
          <ul aria-label="Low scores on past seasons" className="mt-2 text-sm">
            {lowScores.map(({ model, found }) => (
              <li key={model} className="mt-1">
                {modelName(model)}:
                {found.map((item) => <LowScoreSentence key={item.score} {...item} />)}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function PredictionDetails({ match, predictions }: { match: Match; predictions: Prediction[] }) {
  // Only the seasons that were not used to choose the settings are proof of anything.
  const performance = useApi("/api/v1/models/performance", { query: { split: "holdout" } });
  const shared = { predictions, performance };
  const lines = [
    ...new Set(predictions.flatMap((item) => (item.over_under ?? []).map(({ line }) => line))),
  ].sort((first, second) => first - second);

  return (
    <>
      <PredictionStatus predictions={predictions} />
      <div className="mt-6">
        <RequestContent state={performance} loadingText="Loading the verdicts…">
          {() => (
            <p className="text-slate-600">
              Each market says how the models did on past seasons that were not used to choose their
              settings. The base rate only counts how often each result happens, without looking at
              the teams.
            </p>
          )}
        </RequestContent>
      </div>
      <div className="mt-4 grid items-start gap-6 md:grid-cols-2">
        <Market
          {...shared}
          title="1X2"
          market="1x2"
          read={({ outcome }) => [
            { label: "Home win", probability: outcome.home, colour: BLUE },
            { label: "Draw", probability: outcome.draw, colour: NEUTRAL },
            { label: "Away win", probability: outcome.away, colour: ORANGE },
          ]}
        >
          <p className="text-sm text-slate-600">
            Home: {match.home_team.name}. Away: {match.away_team.name}.
          </p>
        </Market>
        <ExpectedGoals match={match} predictions={predictions} />
        {lines.map((line) => (
          <Market
            {...shared}
            key={line}
            title={`Over/Under ${line.toFixed(1)} goals`}
            market={`over_under_${line.toFixed(1)}`}
            read={({ over_under }) => {
              const found = over_under?.find((item) => item.line === line);
              if (!found) return null;
              return [
                { label: `Over ${line.toFixed(1)}`, probability: found.over, colour: BLUE },
                { label: `Under ${line.toFixed(1)}`, probability: found.under, colour: NEUTRAL },
              ];
            }}
          />
        ))}
        <Market
          {...shared}
          title="Both teams to score"
          market="both_teams_to_score"
          read={({ both_teams_to_score: both }) =>
            both && [
              { label: "Yes", probability: both.yes, colour: BLUE },
              { label: "No", probability: both.no, colour: NEUTRAL },
            ]
          }
        />
        <ExactScores {...shared} match={match} />
      </div>
    </>
  );
}

/** The saved predictions of every model for one match. All numbers come from the API. */
export function MatchPredictions({ match }: { match: Match }) {
  const state = useApi("/api/v1/predictions/{match_id}", { path: { match_id: match.id } });
  return (
    <section
      aria-label="Predictions"
      className={`mt-10 ${state.kind === "loading" ? ROOM_FOR_PREDICTIONS : ""}`}
    >
      <h2 className="text-xl font-semibold">Predictions</h2>
      <RequestContent state={state} loadingText="Loading the predictions…">
        {({ predictions, missing_reason }) =>
          predictions.length === 0 ? (
            <EmptyState>
              {missing_reason ? MISSING[missing_reason] : "No prediction is saved for this match."}
            </EmptyState>
          ) : (
            <PredictionDetails match={match} predictions={predictions} />
          )
        }
      </RequestContent>
    </section>
  );
}
