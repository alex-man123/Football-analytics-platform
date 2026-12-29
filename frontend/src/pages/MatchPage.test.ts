import { describe, expect, test } from "vitest";

import openapi from "../../openapi.json";
import { MAX_MATCH_ID, readMatchId } from "./MatchPage";

describe("the ID of a match in the address", () => {
  test.each([
    ["1", 1],
    ["2831", 2831],
    [String(MAX_MATCH_ID), MAX_MATCH_ID],
  ])("%s is accepted", (text, id) => {
    expect(readMatchId(text)).toBe(id);
  });

  test.each([undefined, "", "0", "-1", "+1", "1.5", "1e3", "0x7", " 7", "007", "abc", "7a", "٧"])(
    "%j is refused",
    (text) => {
      expect(readMatchId(text)).toBeNull();
    },
  );

  test("the limits are the ones of the API", () => {
    const id = openapi.paths["/api/v1/matches/{match_id}"].get.parameters[0]!.schema;
    expect(id).toMatchObject({ type: "integer", minimum: 1, maximum: MAX_MATCH_ID });
    expect(readMatchId(String(MAX_MATCH_ID + 1))).toBeNull();
  });
});
