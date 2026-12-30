export interface Part {
  label: string;
  /** From 0 to 1. The parts add up to 1. */
  probability: number;
  /** Class of the background. The label says the same thing without the colour. */
  colour: string;
}

/** Rounding must not turn a small chance into an impossible or a certain result. */
export function formatPercent(probability: number): string {
  const text = (100 * probability).toFixed(1);
  if (text === "0.0" && probability > 0) return "<0.1%";
  if (text === "100.0" && probability < 1) return ">99.9%";
  return `${text}%`;
}

/** The parts of one whole. The numbers are always written, so the bar is only a picture of them. */
export function ProbabilityBar({ parts }: { parts: Part[] }) {
  return (
    <>
      <div aria-hidden="true" className="flex h-3 gap-0.5 overflow-hidden rounded">
        {parts.map(({ label, probability, colour }) => (
          <span key={label} className={colour} style={{ width: `${100 * probability}%` }} />
        ))}
      </div>
      <ul className="mt-1 grid auto-cols-fr grid-flow-col gap-x-1 sm:gap-x-3 text-sm">
        {parts.map(({ label, probability, colour }) => (
          <li key={label}>
            <span aria-hidden="true" className={`mr-1 inline-block size-2.5 rounded-sm ${colour}`} />
            {label} <span className="block font-medium tabular-nums">{formatPercent(probability)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}
