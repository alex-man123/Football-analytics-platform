import { describe, expect, test } from "vitest";

import { formatDay, formatKickoff, formatMoment } from "./dates";

const EVENING = "2026-09-20T19:00:00Z";

describe("a moment", () => {
  test.each([
    ["Europe/Bucharest", EVENING, "20 Sept 2026, 22:00"],
    ["America/Los_Angeles", EVENING, "20 Sept 2026, 12:00"],
    ["Asia/Tokyo", EVENING, "21 Sept 2026, 04:00"],
    // The same hour in UTC, before and after the end of summer time.
    ["Europe/Bucharest", "2026-10-24T19:00:00Z", "24 Oct 2026, 22:00"],
    ["Europe/Bucharest", "2026-10-25T19:00:00Z", "25 Oct 2026, 21:00"],
    // A real midnight is shown as such.
    ["UTC", "2026-01-02T00:00:00Z", "2 Jan 2026, 00:00"],
  ])("in %s, %s is %s", (timeZone, moment, text) => {
    expect(formatMoment(moment, timeZone)).toBe(text);
  });

  test("is in the time zone of the computer when none is given", () => {
    const local = Intl.DateTimeFormat().resolvedOptions().timeZone;
    expect(formatMoment(EVENING)).toBe(formatMoment(EVENING, local));
  });
});

test("a day is the same everywhere", () => {
  expect(formatDay("2026-08-15")).toBe("15 Aug 2026");
});

describe("a kick-off", () => {
  test("with a confirmed time appears in local time", () => {
    const match = { kickoff_at: EVENING, kickoff_confirmed: true };
    expect(formatKickoff(match, "Europe/Bucharest")).toBe("20 Sept 2026, 22:00");
  });

  test.each(["America/Los_Angeles", "UTC", "Asia/Tokyo"])(
    "without a confirmed time keeps its day and shows no hour in %s",
    (timeZone) => {
      const match = { kickoff_at: "2026-12-30T00:00:00Z", kickoff_confirmed: false };
      const text = formatKickoff(match, timeZone);
      expect(text).toBe("30 Dec 2026 · Time to be confirmed");
      expect(text).not.toContain(":");
    },
  );
});
