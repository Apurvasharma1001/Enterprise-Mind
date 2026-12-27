import assert from "node:assert/strict";
import { test } from "node:test";

import type { Evidence, ProjectFacts, RepositoryFact, TechnologyFact } from "./api/projects.ts";
import { countItems, groupDatasets, groupTechnologies } from "./found-items.ts";

const SHOP = { repository_name: "technova/shop" } as RepositoryFact;
const SEARCH = { repository_name: "technova/search" } as RepositoryFact;

function evidence(place: string, repository_name = "technova/shop"): Evidence {
  return { repository_name, place, url: `https://github.test/${repository_name}/${place}` };
}

function technology(name: string, details: Partial<TechnologyFact>): TechnologyFact {
  return { name, category: "library", version: null, evidence: evidence("setup.py"), ...details };
}

function facts(details: Partial<ProjectFacts>): ProjectFacts {
  return { repositories: [SHOP], technologies: [], datasets: [], ...details } as ProjectFacts;
}

test("a technology that several files name is one entry with all of them", () => {
  const groups = groupTechnologies(
    facts({
      technologies: [
        technology("NumPy", { version: ">=2" }),
        technology("NumPy", { evidence: evidence("requirements.txt line 3") }),
        technology("Python", { category: "language" }),
      ],
    }),
  );

  assert.deepEqual(groups, [
    {
      title: "Languages",
      items: [
        {
          name: "Python",
          finds: [{ version: null, place: "setup.py", url: evidence("setup.py").url }],
        },
      ],
    },
    {
      title: "Libraries",
      items: [
        {
          name: "NumPy",
          finds: [
            { version: ">=2", place: "setup.py", url: evidence("setup.py").url },
            {
              version: null,
              place: "requirements.txt line 3",
              url: evidence("requirements.txt line 3").url,
            },
          ],
        },
      ],
    },
  ]);
});

test("a technology counts once, however many files name it", () => {
  const groups = groupTechnologies(
    facts({
      technologies: [
        technology("NumPy", {}),
        technology("NumPy", { evidence: evidence("requirements.txt line 3") }),
        technology("pandas", {}),
      ],
    }),
  );

  assert.equal(countItems(groups), 2);
});

test("names stand in the order of the alphabet, whether they start with a capital or not", () => {
  const technologies = ["Vite", "maven", "ESLint"].map((name) => technology(name, {}));

  const [group] = groupTechnologies(facts({ technologies }));

  assert.deepEqual(
    group.items.map(({ name }) => name),
    ["ESLint", "maven", "Vite"],
  );
});

test("a place names its repository if the project has several", () => {
  const [group] = groupTechnologies(
    facts({
      repositories: [SHOP, SEARCH],
      technologies: [technology("NumPy", { evidence: evidence("setup.py", "technova/search") })],
    }),
  );

  assert.equal(group.items[0].finds[0].place, "setup.py of technova/search");
});

test("datasets are grouped by where they come from", () => {
  const groups = groupDatasets(
    facts({
      datasets: [
        { name: "squad", kind: "hub", evidence: evidence("train.py line 8") },
        { name: "sales.csv", kind: "local_file", evidence: evidence("report.py line 12") },
      ],
    }),
  );

  assert.deepEqual(
    groups.map(({ title, items }) => [title, items.map(({ name }) => name)]),
    [
      ["Data files", ["sales.csv"]],
      ["From Hugging Face", ["squad"]],
    ],
  );
});
