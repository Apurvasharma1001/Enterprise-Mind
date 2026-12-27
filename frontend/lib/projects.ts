import type {
  Activity,
  CompletionSignal,
  DeclaredStatus,
  ProjectFacts,
  SignalName,
} from "./api/projects.ts";

export type SourceLink = { text: string; url: string };

export const STATUS_NAMES: Record<DeclaredStatus, string> = {
  planned: "Planned",
  in_progress: "In progress",
  completed: "Completed",
  on_hold: "On hold",
};

export const ACTIVITY_NAMES: Record<Activity, string> = {
  completed: "Completed",
  archived: "Archived",
  active: "Active",
  inactive: "Inactive",
  unknown: "Not known",
};

/** Writes a range such as "67 to 80%", or one number if both ends are the same. */
export function describeRange([lowest, highest]: [number, number]): string {
  return lowest === highest ? `${lowest}%` : `${lowest} to ${highest}%`;
}

/** Writes how far a signal is. What people declare is only a percentage, without counts. */
export function describeSignal({ name, done, total, percentage }: CompletionSignal): string {
  return name.startsWith("declared") ? `${percentage}%` : `${done} of ${total} (${percentage}%)`;
}

/** Lists what shows on GitHub that a part is done. What people declare is not shown there. */
export function listSources(name: SignalName, facts: ProjectFacts): SourceLink[] {
  switch (name) {
    case "closed milestones":
      return facts.milestones
        .filter((milestone) => !milestone.is_open)
        .map(({ title, repository_name, url }) => ({
          text: addRepository(title, repository_name, facts),
          url,
        }));
    case "closed issues":
      return facts.repositories
        .filter((repository) => repository.closed_issues > 0)
        .map(({ closed_issues, repository_name, url }) => ({
          text: `${closed_issues} in ${repository_name}`,
          url: `${url}/issues`,
        }));
    case "done items of the README checklist":
      return facts.checklist_items
        .filter((item) => item.is_done)
        .map(({ text, evidence }) => ({ text, url: evidence.url }));
    default:
      return [];
  }
}

/** Adds the repository, as in "setup.py of technova/shop", if the project has more than one. */
export function addRepository(name: string, repositoryName: string, facts: ProjectFacts): string {
  return facts.repositories.length > 1 ? `${name} of ${repositoryName}` : name;
}

/** Writes a number with its noun: "1 commit" or "3 commits". */
export function countOf(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}
