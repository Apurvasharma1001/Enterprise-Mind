import type { DatasetKind, Evidence, ProjectFacts, TechnologyCategory } from "./api/projects.ts";
import { addRepository } from "./projects.ts";

export type Find = { version: string | null; place: string; url: string };
export type FoundItem = { name: string; finds: Find[] };
export type FoundGroup = { title: string; items: FoundItem[] };

type Fact = { kind: string; name: string; version: string | null; evidence: Evidence };

const TECHNOLOGY_TITLES: Record<TechnologyCategory, string> = {
  language: "Languages",
  framework: "Frameworks",
  database: "Databases",
  tool: "Tools",
  library: "Libraries",
};
const DATASET_TITLES: Record<DatasetKind, string> = {
  local_file: "Data files",
  kaggle: "From Kaggle",
  hub: "From Hugging Face",
  url: "From the web",
  library: "Loaded by a library",
};

/** Lists each technology once, with every file that names it. */
export function groupTechnologies(facts: ProjectFacts): FoundGroup[] {
  const technologies = facts.technologies.map((fact) => ({ ...fact, kind: fact.category }));
  return groupByKind(TECHNOLOGY_TITLES, technologies, facts);
}

/** Lists each dataset once, with every place that shows it. */
export function groupDatasets(facts: ProjectFacts): FoundGroup[] {
  const datasets = facts.datasets.map((fact) => ({ ...fact, version: null }));
  return groupByKind(DATASET_TITLES, datasets, facts);
}

export function countItems(groups: FoundGroup[]): number {
  return groups.reduce((total, group) => total + group.items.length, 0);
}

function groupByKind(
  titles: Record<string, string>,
  found: Fact[],
  facts: ProjectFacts,
): FoundGroup[] {
  return Object.entries(titles)
    .map(([kind, title]) => {
      const ofKind = found.filter((fact) => fact.kind === kind);
      const items = [...Map.groupBy(ofKind, (fact) => fact.name)]
        .map(([name, sameName]) => ({
          name,
          finds: sameName.map(({ version, evidence: { place, repository_name, url } }) => ({
            version,
            place: addRepository(place, repository_name, facts),
            url,
          })),
        }))
        // The API lists all capital letters first, so "Vite" would stand before "maven".
        .sort((first, second) => first.name.localeCompare(second.name));
      return { title, items };
    })
    .filter((group) => group.items.length > 0);
}
