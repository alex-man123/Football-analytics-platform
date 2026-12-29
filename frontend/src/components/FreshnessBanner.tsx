import type { ApiData } from "../api/client";
import { useApi } from "../api/useApi";
import { formatDay } from "../dates";
import { EmptyState } from "./EmptyState";
import { RequestContent } from "./RequestContent";

type League = ApiData<"/api/v1/leagues">[number];
type Freshness = League["freshness"];

// Every reason of the API needs a text here. A new one stops the build until it has one.
const REASONS: Record<Freshness["reasons"][number], (freshness: Freshness) => string> = {
  missing_results: ({ missing_results: count }) =>
    `${count} ${count === 1 ? "result is" : "results are"} overdue or in conflict.`,
  no_known_results: () => "No result is known.",
  no_recent_import: () => "No upcoming match is known, and no data was imported recently.",
};

function describe({ freshness }: League): string {
  const sentences = freshness.reasons.map((reason) => REASONS[reason](freshness));
  if (freshness.latest_result_at !== null) {
    // Only the day: the API does not say whether the hour of this match was confirmed.
    sentences.unshift(`Latest result: ${formatDay(freshness.latest_result_at)}.`);
  }
  return sentences.join(" ");
}

function OutdatedLeagues({ leagues }: { leagues: League[] }) {
  return (
    <div role="status" className="my-4 border-l-4 border-amber-600 bg-amber-50 px-4 py-3">
      <p className="font-semibold">Warning: data is not up to date</p>
      <ul className="mt-1">
        {leagues.map((league) => (
          <li key={league.code}>
            <span className="font-medium">{league.name}</span>: {describe(league)}
          </li>
        ))}
      </ul>
      <p className="mt-1">
        Do not treat the predictions for {leagues.length === 1 ? "this league" : "these leagues"} as
        up to date.
      </p>
    </div>
  );
}

/**
 * Warns on every page when the data of a league is not up to date.
 *
 * The backend decides; nothing is calculated here. When everything is up to date it says
 * nothing, because the application may stay open longer than that is true.
 */
export function FreshnessBanner() {
  const state = useApi("/api/v1/leagues", {});
  const hasNothingToSay =
    state.kind === "loaded" &&
    state.data.length > 0 &&
    state.data.every((league) => league.freshness.status === "current");

  return (
    <section
      aria-label={hasNothingToSay ? undefined : "Data freshness"}
      className="mx-auto w-full max-w-5xl px-4"
    >
      {state.kind === "failed" && (
        <p className="pt-3 font-medium">Could not check whether the data is up to date.</p>
      )}
      <RequestContent state={state} loadingText="Checking whether the data is up to date…">
        {(leagues) => {
          if (leagues.length === 0) return <EmptyState>There is no football data yet.</EmptyState>;
          const outdated = leagues.filter((league) => league.freshness.status === "outdated");
          return outdated.length > 0 && <OutdatedLeagues leagues={outdated} />;
        }}
      </RequestContent>
    </section>
  );
}
