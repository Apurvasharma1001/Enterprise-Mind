import assert from "node:assert/strict";
import { test } from "node:test";

import type { ProjectFacts } from "./api/projects.ts";
import { addRepository, countOf, describeRange, describeSignal, listSources } from "./projects.ts";

test("a range names both ends, or one number if they are the same", () => {
  assert.equal(describeRange([67, 80]), "67 to 80%");
  assert.equal(describeRange([100, 100]), "100%");
});

test("a counted signal shows its counts, and a declared one only its percentage", () => {
  const counted = { name: "closed milestones", done: 2, total: 3, percentage: 67 } as const;
  const declared = { name: "declared progress", done: 80, total: 100, percentage: 80 } as const;

  assert.equal(describeSignal(counted), "2 of 3 (67%)");
  assert.equal(describeSignal(declared), "80%");
});

test("the sources of a signal are what is done, and not what is left to do", () => {
  const repository_name = "technova/shop";
  const readme = { repository_name, place: "README.md line 3" };
  const facts = {
    repositories: [
      { repository_name, url: "https://github.test/shop", open_issues: 2, closed_issues: 4 },
    ],
    milestones: [
      {
        repository_name,
        title: "v1.0",
        url: "https://github.test/shop/milestones",
        is_open: false,
      },
      { repository_name, title: "v1.1", url: "https://github.test/shop/milestones", is_open: true },
    ],
    checklist_items: [
      { text: "Refunds", is_done: true, evidence: { ...readme, url: "https://github.test/#L3" } },
      { text: "Payouts", is_done: false, evidence: { ...readme, url: "https://github.test/#L4" } },
    ],
  } as ProjectFacts;

  assert.deepEqual(listSources("closed milestones", facts), [
    { text: "v1.0", url: "https://github.test/shop/milestones" },
  ]);
  assert.deepEqual(listSources("closed issues", facts), [
    { text: "4 in technova/shop", url: "https://github.test/shop/issues" },
  ]);
  assert.deepEqual(listSources("done items of the README checklist", facts), [
    { text: "Refunds", url: "https://github.test/#L3" },
  ]);
  assert.deepEqual(listSources("declared progress", facts), []);
});

test("the repository is named only if the project has several", () => {
  const one = { repositories: [{}] } as ProjectFacts;
  const two = { repositories: [{}, {}] } as ProjectFacts;

  assert.equal(addRepository("setup.py", "technova/shop", one), "setup.py");
  assert.equal(addRepository("setup.py", "technova/shop", two), "setup.py of technova/shop");
});

test("a noun follows its number", () => {
  assert.deepEqual(
    [0, 1, 2].map((count) => countOf(count, "commit")),
    ["0 commits", "1 commit", "2 commits"],
  );
});
