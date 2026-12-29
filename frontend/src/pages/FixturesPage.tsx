import { useRef } from "react";
import { Link, useSearchParams } from "react-router";

import { useApi } from "../api/useApi";
import { EmptyState } from "../components/EmptyState";
import { FixtureList } from "../components/FixtureList";
import { LeagueFilter } from "../components/LeagueFilter";
import { Page } from "../components/Page";
import { PAGE_SIZE, PageLink, Pagination, readPage } from "../components/Pagination";
import { RequestContent } from "../components/RequestContent";
import { SeasonFilter } from "../components/SeasonFilter";

/** The year in which a season starts, or null when the address has no possible year. */
export function readSeason(text: string | null): number | null {
  return text && /^(19|20)[0-9]{2}$/.test(text) ? Number(text) : null;
}

// About the height of a full page of matches. "Back" returns to the earlier scroll position
// before the matches arrive, so the page must already be long enough.
const ROOM_FOR_THE_LIST = "min-h-[125rem] sm:min-h-[100rem] lg:min-h-[70rem]";

/** The address is the only place that holds the filters and the page. */
export function FixturesPage() {
  const [address, setAddress] = useSearchParams();
  const results = useRef<HTMLElement>(null);
  const league = address.get("league") || null;
  const season = readSeason(address.get("season"));
  const page = readPage(address.get("page"));
  const offset = (page - 1) * PAGE_SIZE;
  const state = useApi("/api/v1/fixtures", {
    query: { league, season, limit: PAGE_SIZE, offset },
  });

  const seasons = useApi("/api/v1/seasons", {});
  // One problem, one message. The error of the matches covers the filters too, and its
  // "Try again" also repairs the seasons. The leagues are repaired from the banner.
  const isExplained = state.kind === "failed";
  const matches: typeof state = isExplained
    ? {
        ...state,
        retry: () => {
          state.retry();
          if (seasons.kind === "failed") seasons.retry();
        },
      }
    : state;

  function filter(name: "league" | "season", value: string | null) {
    const changed = new URLSearchParams(address);
    if (value === null) changed.delete(name);
    else changed.set(name, value);
    // Page 5 of the earlier list means nothing in the new one.
    changed.delete("page");
    setAddress(changed, { preventScrollReset: true });
  }
  const focusResults = () => results.current?.focus({ preventScroll: true });

  return (
    <Page title="Fixtures">
      <p className="text-slate-600">Matches that have not started yet. Times are in your time zone.</p>
      <div className="mt-4 grid gap-4 sm:max-w-lg sm:grid-cols-2">
        <LeagueFilter
          value={league}
          onChange={(value) => filter("league", value)}
          isExplained={isExplained}
        />
        <SeasonFilter
          value={season === null ? null : String(season)}
          onChange={(value) => filter("season", value)}
          isExplained={isExplained}
          state={seasons}
        />
      </div>
      <section
        ref={results}
        tabIndex={-1}
        aria-label="Matches"
        className={`mt-6 ${state.kind === "loading" ? ROOM_FOR_THE_LIST : ""}`}
      >
        <RequestContent state={matches} loadingText="Loading the matches…">
          {({ items, total }) => {
            if (total === 0) {
              if (league === null && season === null) {
                return <EmptyState>There are no upcoming matches.</EmptyState>;
              }
              return (
                <>
                  <EmptyState>There are no upcoming matches for these filters.</EmptyState>
                  <Link to={{ search: "" }} onClick={focusResults} className="font-medium underline">
                    Show all matches
                  </Link>
                </>
              );
            }
            if (items.length === 0) {
              return (
                <>
                  <EmptyState>This list has no page {page}.</EmptyState>
                  <PageLink page={1} onClick={focusResults}>Go to the first page</PageLink>
                </>
              );
            }
            return (
              <>
                <p role="status" className="mb-3 text-slate-600">
                  Matches {offset + 1} to {offset + items.length} of {total}
                </p>
                <FixtureList fixtures={items} />
                <Pagination page={page} total={total} onLeave={focusResults} />
              </>
            );
          }}
        </RequestContent>
      </section>
    </Page>
  );
}
