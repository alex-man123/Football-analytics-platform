import { useLeagues } from "../leagues";
import { FilterSelect, type FilterProps } from "./FilterSelect";

export function LeagueFilter(props: FilterProps) {
  return (
    <FilterSelect
      {...props}
      label="League"
      allText="All leagues"
      state={useLeagues()}
      options={(leagues) => leagues.map(({ code, name }) => ({ value: code, text: name }))}
    />
  );
}
