import { useId, useRef } from "react";

import type { RequestState } from "../api/useApi";

export interface FilterProps {
  /** Null when the filter is not used. */
  value: string | null;
  onChange: (value: string | null) => void;
  /** True when the page already shows an error that covers the missing choices too. */
  isExplained: boolean;
}

interface Props<T> extends FilterProps {
  label: string;
  /** The choice that does not filter, such as "All leagues". */
  allText: string;
  state: RequestState<T>;
  options: (data: T) => { value: string; text: string }[];
}

/** A filter whose choices come from the API. */
export function FilterSelect<T>(props: Props<T>) {
  const { label, allText, value, onChange, isExplained, state, options } = props;
  const id = useId();
  const select = useRef<HTMLSelectElement>(null);
  const known = state.kind === "loaded" ? options(state.data) : [];
  const showsProblem = state.kind === "failed" && !isExplained;
  const isListed = value === null || known.some((option) => option.value === value);

  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium">{label}</label>
      <select
        id={id}
        ref={select}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value || null)}
        aria-describedby={showsProblem ? `${id}-problem` : undefined}
        className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2"
      >
        <option value="">{allText}</option>
        {/* The address can hold any value. The filter always says which one is applied. */}
        {!isListed && <option value={value}>{value}</option>}
        {known.map((option) => (
          <option key={option.value} value={option.value}>{option.text}</option>
        ))}
      </select>
      {showsProblem && (
        <p className="mt-1 text-sm text-red-700">
          <span id={`${id}-problem`}>The choices could not be loaded.</span>{" "}
          <button
            type="button"
            aria-describedby={`${id}-problem`}
            onClick={() => {
              // The button disappears, and the keyboard must not lose its place.
              select.current?.focus();
              state.retry();
            }}
            className="font-medium underline"
          >
            Try again
          </button>
        </p>
      )}
    </div>
  );
}
