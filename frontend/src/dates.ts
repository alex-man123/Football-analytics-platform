/** Dates and times for people. The API sends moments in UTC; the page shows local time. */

const DAY = { day: "numeric", month: "short", year: "numeric" } as const;
const LANGUAGE = "en-GB";

/** A moment, such as "20 Sept 2026, 22:00". `timeZone` is only for tests. */
export function formatMoment(moment: string, timeZone?: string): string {
  const format = { ...DAY, hour: "2-digit", minute: "2-digit", timeZone } as const;
  return new Date(moment).toLocaleString(LANGUAGE, format);
}

/**
 * A day without an hour, such as the start of a season.
 *
 * It stays in UTC. In local time, 00:00 UTC is still the day before in America.
 */
export function formatDay(day: string): string {
  return new Date(day).toLocaleDateString(LANGUAGE, { ...DAY, timeZone: "UTC" });
}

export interface Kickoff {
  kickoff_at: string;
  kickoff_confirmed: boolean;
}

/** Without a confirmed time only the day is known, and the 00:00 from the API is not real. */
export function formatKickoff(match: Kickoff, timeZone?: string): string {
  if (match.kickoff_confirmed) return formatMoment(match.kickoff_at, timeZone);
  return `${formatDay(match.kickoff_at)} · Time to be confirmed`;
}
