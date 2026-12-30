import { Link, useParams } from "react-router";

import { useApi, type RequestState } from "../api/useApi";
import { EmptyState } from "../components/EmptyState";
import { MatchPredictions } from "../components/MatchPredictions";
import { MatchDifferences, MatchSources } from "../components/MatchReports";
import { MatchSummary, type Match } from "../components/MatchSummary";
import { Page } from "../components/Page";
import { RequestContent } from "../components/RequestContent";
import { TeamForms } from "../components/TeamForm";
import { NotFoundPage } from "./NotFoundPage";

// The largest ID that the API accepts.
export const MAX_MATCH_ID = 2_147_483_647;

/** The ID from the address, or null when no match can have it. */
export function readMatchId(text: string | undefined): number | null {
  // Number() alone would also accept "", "1e3", " 7" and "0x7".
  if (!text || !/^[1-9][0-9]*$/.test(text)) return null;
  const id = Number(text);
  return id <= MAX_MATCH_ID ? id : null;
}

export function MatchPage() {
  // Checked before anything is read, so a wrong address never reaches the API.
  const matchId = readMatchId(useParams().id);
  if (matchId === null) return <NotFoundPage />;
  return <Page title="Match Analysis"><MatchAnalysis matchId={matchId} /></Page>;
}

// About the height of a match with both forms and the predictions. "Back" returns to the
// earlier scroll position before the match arrives, so the page must already be long enough.
const ROOM_FOR_THE_MATCH = "min-h-[494rem] md:min-h-[278rem]";

function MatchAnalysis({ matchId }: { matchId: number }) {
  const answer = useApi("/api/v1/matches/{match_id}", { path: { match_id: matchId } });
  // The API works, but it has no such match. "Try again" would not help.
  const isUnknown =
    answer.kind === "failed" &&
    answer.problem.kind === "http" &&
    answer.problem.error?.code === "match_not_found";
  const state: RequestState<Match | null> = isUnknown ? { kind: "loaded", data: null } : answer;

  return (
    <div className={state.kind === "loading" ? ROOM_FOR_THE_MATCH : undefined}>
      <RequestContent state={state} loadingText="Loading the match…">
        {(match) =>
          match === null ? (
            <>
              <EmptyState>There is no match with the number {matchId}.</EmptyState>
              <Link to="/fixtures" className="font-medium underline">Go to the Fixtures</Link>
            </>
          ) : (
            <>
              <MatchSummary match={match} />
              <MatchDifferences match={match} />
              <TeamForms match={match} />
              <MatchPredictions match={match} />
              <MatchSources match={match} />
            </>
          )
        }
      </RequestContent>
    </div>
  );
}
