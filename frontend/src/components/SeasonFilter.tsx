import type { ApiData } from "../api/client";
import { useApi } from "../api/useApi";
import { FilterSelect, type FilterProps } from "./FilterSelect";

/** Every league has its own seasons, but a season such as 2026/27 is one choice. */
function listSeasons(seasons: ApiData<"/api/v1/seasons">) {
  const labels = new Map(seasons.map((season) => [String(season.start_year), season.label]));
  return [...labels].map(([value, text]) => ({ value, text }));
}

export function SeasonFilter(props: FilterProps) {
  return (
    <FilterSelect
      {...props}
      label="Season"
      allText="All seasons"
      state={useApi("/api/v1/seasons", {})}
      options={listSeasons}
    />
  );
}
