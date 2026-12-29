import type { ApiData } from "../api/client";
import type { RequestState } from "../api/useApi";
import { FilterSelect, type FilterProps } from "./FilterSelect";

type Seasons = ApiData<"/api/v1/seasons">;

/** Every league has its own seasons, but a season such as 2026/27 is one choice. */
function listSeasons(seasons: Seasons) {
  const labels = new Map(seasons.map((season) => [String(season.start_year), season.label]));
  return [...labels].map(([value, text]) => ({ value, text }));
}

export function SeasonFilter(props: FilterProps & { state: RequestState<Seasons> }) {
  return (
    <FilterSelect
      {...props}
      label="Season"
      allText="All seasons"
      options={listSeasons}
    />
  );
}
