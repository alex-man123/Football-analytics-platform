import type { ApiData } from "../api/client";
import { formatDay, formatMoment } from "../dates";
import { joinNames, modelName } from "../models";

export type Prediction = ApiData<"/api/v1/predictions/{match_id}">["predictions"][number];

const TITLES: Record<Prediction["state"], string> = {
  current: "Current",
  outdated: "Not current",
  superseded: "Not current",
  closed: "Made before the match",
};

const REASONS: Record<Prediction["state_reasons"][number], string> = {
  missing_results: "Some earlier matches still have no result.",
  conflicting_results: "Some results are in conflict, so they are not used.",
  no_recent_import: "No data was imported recently.",
  results_changed: "Results were added or corrected after the prediction was made.",
  match_started: "The prediction was made before the scheduled kick-off, and can no longer change.",
  match_postponed: "The match was postponed.",
  match_cancelled: "The match was cancelled.",
};

const CONFIDENCE: Record<Prediction["confidence"], string> = { normal: "Normal", reduced: "Reduced" };

/** "cold_start: the home team has…" becomes "The home team has…". */
function describeWarning(warning: string): string {
  const text = warning.replace(/^[a-z_]+: /, "");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Models with the same facts are described once. They usually are predicted together. */
function groupByFacts(predictions: Prediction[]): Prediction[][] {
  const groups = new Map<string, Prediction[]>();
  for (const item of predictions) {
    const facts = JSON.stringify([
      item.state,
      item.state_reasons,
      item.confidence,
      item.confidence_when_generated,
      item.generated_at,
      item.data_cutoff_at,
      item.inputs.latest_result_at,
    ]);
    groups.set(facts, [...(groups.get(facts) ?? []), item]);
  }
  return [...groups.values()];
}

function describeConfidence(item: Prediction): [string, string][] {
  const before: [string, string] = [
    "Confidence when it was made",
    CONFIDENCE[item.confidence_when_generated],
  ];
  // The present confidence of a closed prediction is always reduced, which says nothing.
  if (item.state === "closed") return [before];
  const now: [string, string] = ["Confidence", CONFIDENCE[item.confidence]];
  return item.confidence === item.confidence_when_generated ? [now] : [now, before];
}

function Warnings({ predictions }: { predictions: Prediction[] }) {
  const warnings = [...new Set(predictions.flatMap((item) => item.warnings))];
  if (warnings.length === 0) return null;
  return (
    <>
      <p className="mt-3 font-medium">Warnings when it was made</p>
      <ul className="list-disc pl-5">
        {warnings.map((warning) => {
          const models = predictions.filter((item) => item.warnings.includes(warning));
          const names = joinNames(models.map((item) => modelName(item.model)));
          return (
            <li key={warning}>
              {models.length < predictions.length && `${names}: `}
              {describeWarning(warning)}.
            </li>
          );
        })}
      </ul>
    </>
  );
}

function StatusBox({ predictions }: { predictions: Prediction[] }) {
  const [first] = predictions;
  if (!first) return null;
  const isOld = first.state === "outdated" || first.state === "superseded";
  const colours = isOld ? "border-amber-600 bg-amber-50" : "border-slate-400 bg-white";
  const facts = [
    ["Made", formatMoment(first.generated_at)],
    ["Results known on", formatMoment(first.data_cutoff_at)],
    [
      "Latest result used",
      // Only the day: the API does not say whether the hour of that match was confirmed.
      first.inputs.latest_result_at ? formatDay(first.inputs.latest_result_at) : "None",
    ],
    ...describeConfidence(first),
  ];
  return (
    <li className={`mt-4 border-l-4 px-4 py-3 ${colours}`}>
      <h3 className="font-semibold">
        {isOld && "Warning: "}
        {TITLES[first.state]}
      </h3>
      <p>{joinNames(predictions.map((item) => `${modelName(item.model)} ${item.version}`))}</p>
      {first.state_reasons.length > 0 && (
        <p className="mt-1">
          {first.state_reasons.map((reason) => REASONS[reason]).join(" ")}
          {isOld && " Do not treat this prediction as up to date."}
        </p>
      )}
      <dl className="mt-3 grid gap-x-4 sm:grid-cols-[15rem_1fr]">
        {facts.map(([name, value]) => (
          <div key={name} className="sm:contents">
            <dt className="text-sm text-slate-600 sm:text-base">{name}</dt>
            <dd className="mb-1 font-medium sm:mb-0">{value}</dd>
          </div>
        ))}
      </dl>
      <Warnings predictions={predictions} />
    </li>
  );
}

/** Which models made the predictions, when, with what data, and whether they are still valid. */
export function PredictionStatus({ predictions }: { predictions: Prediction[] }) {
  return (
    <ul aria-label="State of the predictions">
      {groupByFacts(predictions).map((group) => (
        <StatusBox key={group[0]!.model} predictions={group} />
      ))}
    </ul>
  );
}
