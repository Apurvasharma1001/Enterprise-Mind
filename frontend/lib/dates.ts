const MILLISECONDS_OF_A_DAY = 24 * 60 * 60 * 1000;
const DAYS_OF_A_MONTH = 30;
const DAYS_OF_A_YEAR = 365;

// In UTC, because the answers to questions name the days in UTC too.
const DATE = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const DISTANCE = new Intl.RelativeTimeFormat("en", { numeric: "auto" });

/** Writes the day of a moment, such as "4 Dec 2026". */
export function describeDay(moment: string): string {
  return DATE.format(new Date(moment));
}

/** Says how far away a day is: "yesterday", "23 days ago", "5 months ago" or "in 19 days". */
export function describeDistance(moment: string, now = new Date()): string {
  const days = countDays(Date.parse(moment)) - countDays(now.getTime());
  if (Math.abs(days) < 2 * DAYS_OF_A_MONTH) {
    return DISTANCE.format(days, "day");
  }
  if (Math.abs(days) < 2 * DAYS_OF_A_YEAR) {
    return DISTANCE.format(Math.trunc(days / DAYS_OF_A_MONTH), "month");
  }
  return DISTANCE.format(Math.trunc(days / DAYS_OF_A_YEAR), "year");
}

/** Counts whole days, so that yesterday evening is "yesterday" in the morning already. */
function countDays(milliseconds: number): number {
  return Math.floor(milliseconds / MILLISECONDS_OF_A_DAY);
}
