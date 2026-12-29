import { useParams } from "react-router";

import { Page } from "../components/Page";
import { NotFoundPage } from "./NotFoundPage";
import { NotReady } from "./NotReady";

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
  return <Page title="Match Analysis"><NotReady /></Page>;
}
