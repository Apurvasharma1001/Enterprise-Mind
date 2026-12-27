import assert from "node:assert/strict";
import { test } from "node:test";

import { describeDay, describeDistance } from "./dates.ts";

const NOW = new Date("2026-12-27T05:30:00Z");

test("a day is written in UTC, like in the answers", () => {
  assert.equal(describeDay("2026-12-04T23:59:00Z"), "4 Dec 2026");
  assert.equal(describeDay("2026-12-04T01:00:00+05:30"), "3 Dec 2026");
});

test("the distance counts days of the calendar, not periods of 24 hours", () => {
  assert.equal(describeDistance("2026-12-27T00:00:00Z", NOW), "today");
  assert.equal(describeDistance("2026-12-26T23:59:00Z", NOW), "yesterday");
  assert.equal(describeDistance("2026-12-28T00:01:00Z", NOW), "tomorrow");
});

test("a longer distance is told in months or years", () => {
  assert.equal(describeDistance("2026-12-04T10:00:00Z", NOW), "23 days ago");
  assert.equal(describeDistance("2027-01-15T00:00:00Z", NOW), "in 19 days");
  assert.equal(describeDistance("2026-10-29T10:00:00Z", NOW), "59 days ago");
  assert.equal(describeDistance("2026-10-28T10:00:00Z", NOW), "2 months ago");
  assert.equal(describeDistance("2024-12-28T10:00:00Z", NOW), "24 months ago");
  assert.equal(describeDistance("2024-12-27T10:00:00Z", NOW), "2 years ago");
});
