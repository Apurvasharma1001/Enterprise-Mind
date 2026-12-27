import type { Role } from "./hierarchy";
import { getAsSignedIn } from "./signed-in";

export type DeclaredStatus = "planned" | "in_progress" | "completed" | "on_hold";
export type Activity = "completed" | "archived" | "active" | "inactive" | "unknown";
export type SignalName =
  | "declared progress"
  | "declared completed"
  | "closed milestones"
  | "closed issues"
  | "done items of the README checklist";
export type TechnologyCategory = "language" | "framework" | "library" | "tool" | "database";
export type DatasetKind = "local_file" | "hub" | "kaggle" | "url" | "library";

export type Project = {
  id: number;
  team_id: number;
  name: string;
  description: string | null;
  declared_status: DeclaredStatus;
};

/** What shows a fact on GitHub. The place of a file is its path, with the line if it is known. */
export type Evidence = {
  repository_name: string;
  place: string;
  url: string;
};

export type CompletionSignal = {
  name: SignalName;
  done: number;
  total: number;
  percentage: number;
};

export type CompletionEstimate = {
  percentage_range: [number, number] | null;
  signals: CompletionSignal[];
};

export type RepositoryFact = {
  repository_name: string;
  url: string;
  is_archived: boolean;
  last_commit_at: string | null;
  pushed_at: string | null;
  last_synced_at: string | null;
  open_issues: number;
  closed_issues: number;
  latest_release: string | null;
};

export type MilestoneFact = {
  repository_name: string;
  title: string;
  url: string;
  is_open: boolean;
  due_on: string | null;
};

export type PlannedIssueFact = {
  repository_name: string;
  milestone: string;
  number: number;
  title: string;
  url: string;
};

export type ChecklistFact = {
  text: string;
  is_done: boolean;
  evidence: Evidence;
};

export type PersonFact = {
  name: string;
  role: Role | null;
  team_name: string | null;
  is_declared_member: boolean;
  commit_count: number;
  last_commit_at: string | null;
};

export type TechnologyFact = {
  name: string;
  category: TechnologyCategory;
  version: string | null;
  evidence: Evidence;
};

export type DatasetFact = {
  name: string;
  kind: DatasetKind;
  evidence: Evidence;
};

export type FileFact = {
  language: string | null;
  evidence: Evidence;
};

export type ProjectFacts = {
  activity: Activity;
  last_commit_at: string | null;
  completion: CompletionEstimate;
  repositories: RepositoryFact[];
  milestones: MilestoneFact[];
  planned_issues: PlannedIssueFact[];
  checklist_items: ChecklistFact[];
  people: PersonFact[];
  technologies: TechnologyFact[];
  datasets: DatasetFact[];
  files: FileFact[];
};

export function listProjects(): Promise<Project[]> {
  return getAsSignedIn("/api/projects");
}

export function getProject(id: number): Promise<Project> {
  return getAsSignedIn(`/api/projects/${id}`);
}

export function getProjectFacts(id: number): Promise<ProjectFacts> {
  return getAsSignedIn(`/api/projects/${id}/facts`);
}
