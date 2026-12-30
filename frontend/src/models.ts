import type { ApiData } from "./api/client";

export type Performance = ApiData<"/api/v1/models/performance">;
type Comparison = Performance[number]["comparisons"][number];

/** One model as it was when it made a prediction. A verdict never applies to another version. */
export interface ModelVersion {
  model: string;
  version: string;
}

const NAMES: Record<string, string> = {
  "dixon-coles": "Dixon-Coles",
  poisson: "Poisson",
  elo: "Elo",
};

/** A retired model, which has no name here, is shown with its code. */
export function modelName(code: string): string {
  return NAMES[code] ?? code;
}

/** Such as "Dixon-Coles, Poisson and Elo". */
export function joinNames(names: string[]): string {
  return new Intl.ListFormat("en-GB").format(names);
}

const AGAINST_BASE_RATE: Record<Comparison["verdict"], string> = {
  better: "Better than the base rate",
  not_clear: "No clear advantage over the base rate",
  worse: "Worse than the base rate",
};

export interface Verdict {
  sentences: string[];
  /** For the models that were measured: the numbers behind the sentences. */
  numbers: { model: string; sampleSize: number; from: string; to: string; comparison: Comparison }[];
}

function findResult(performance: Performance, market: string, { model, version }: ModelVersion) {
  return performance.find(
    (item) => item.market === market && item.model.name === model && item.model.version === version,
  );
}

/** What the saved results say about some models on one market. Nothing is calculated here. */
export function findVerdict(performance: Performance, market: string, models: ModelVersion[]): Verdict {
  const isReference = ({ model, version }: ModelVersion) =>
    performance.some(
      (item) => item.model.role === "reference" && item.model.name === model && item.model.version === version,
    );
  const found = models.map(({ model, version }) => {
    const result = findResult(performance, market, { model, version });
    return { model, version, result, comparison: result?.comparisons.find(isReference) };
  });

  const against = found.map(({ comparison }) =>
    comparison ? AGAINST_BASE_RATE[comparison.verdict] : "No saved verdict for this version",
  );
  const sentences =
    new Set(against).size === 1
      ? [`${against[0]}.`]
      : found.map(({ model }, place) => `${modelName(model)}: ${against[place]}.`);

  const pairs = found.flatMap((first, place) =>
    found.slice(place + 1).map((second) => ({
      first: modelName(first.model),
      second: modelName(second.model),
      verdict: first.result?.comparisons.find(
        ({ model, version }) => model === second.model && version === second.version,
      )?.verdict,
    })),
  );
  if (pairs.length > 0 && pairs.every(({ verdict }) => verdict === "not_clear")) {
    sentences.push(`No clear difference between ${joinNames(models.map(({ model }) => modelName(model)))}.`);
  } else {
    for (const { first, second, verdict } of pairs) {
      if (verdict === "better") sentences.push(`${first} was better than ${second}.`);
      if (verdict === "worse") sentences.push(`${second} was better than ${first}.`);
      if (verdict === "not_clear") sentences.push(`No clear difference between ${first} and ${second}.`);
    }
  }

  const numbers = found.flatMap(({ model, result, comparison }) =>
    result && comparison
      ? [{ model, sampleSize: result.sample_size, from: result.period_start, to: result.period_end, comparison }]
      : [],
  );
  return { sentences, numbers };
}

export interface LowScore {
  score: string;
  /** The average probability before the matches, and how often the score really happened. */
  predicted: number;
  observed: number;
}

/** How 0-0 and 1-1 were predicted on past seasons. Empty when it is not saved for this version. */
export function findLowScores(performance: Performance, model: ModelVersion): LowScore[] {
  // The contract does not describe the metrics, so nothing about their form is certain.
  const saved = findResult(performance, "exact_score", model)?.metrics["low_scores"] as
    | Record<string, Partial<Record<string, unknown>> | null>
    | null
    | undefined;
  return ["0-0", "1-1"].flatMap((score) => {
    const { predicted, observed } = saved?.[score] ?? {};
    return typeof predicted === "number" && typeof observed === "number"
      ? [{ score, predicted, observed }]
      : [];
  });
}
