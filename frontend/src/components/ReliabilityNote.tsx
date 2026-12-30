import type { RequestState } from "../api/useApi";
import { formatDay } from "../dates";
import { findVerdict, modelName, type ModelVersion, type Performance } from "../models";

/** With its sign, because negative means better. */
function formatDifference(value: number): string {
  return new Intl.NumberFormat("en-GB", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 4,
    signDisplay: "exceptZero",
  }).format(value);
}

interface Props {
  market: string;
  models: ModelVersion[];
  state: RequestState<Performance>;
}

/** How much the probabilities of one market can be trusted, from the results on past seasons. */
export function ReliabilityNote({ market, models, state }: Props) {
  // The section above says why, and offers to read the verdicts again.
  if (state.kind === "failed") {
    return <p className="mt-4 text-sm font-medium">The verdict could not be read.</p>;
  }
  if (state.kind === "loading") return null;

  const { sentences, numbers } = findVerdict(state.data, market, models);
  return (
    <div className="mt-4 border-t border-slate-200 pt-3 text-sm">
      <p>
        <span className="font-medium">On past seasons:</span> {sentences.join(" ")}
      </p>
      {numbers.length > 0 && (
        <details className="mt-1 text-slate-600">
          <summary className="cursor-pointer">Size of the difference</summary>
          <p className="mt-1">
            Difference in Log Loss from the base rate, with its 95% interval. Negative is better. When
            the interval contains zero, chance could explain the difference.
          </p>
          <ul className="mt-1">
            {numbers.map(({ model, sampleSize, from, to, comparison }) => (
              <li key={model} className="mt-1">
                {modelName(model)}: {formatDifference(comparison.difference)}, from{" "}
                {formatDifference(comparison.low)} to {formatDifference(comparison.high)}. {sampleSize}{" "}
                matches, {formatDay(from)} to {formatDay(to)}.
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
