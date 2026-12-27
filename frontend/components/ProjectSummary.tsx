import type { ReactNode } from "react";

import { Day } from "@/components/Day";
import type { Team } from "@/lib/api/hierarchy";
import type { Project, ProjectFacts } from "@/lib/api/projects";
import { ACTIVITY_NAMES, STATUS_NAMES } from "@/lib/projects";

type Props = { project: Project; team: Team | undefined; facts: ProjectFacts };

export function ProjectSummary({ project, team, facts }: Props) {
  const entries: [string, ReactNode][] = [
    ["Team", team?.name],
    ["Activity", ACTIVITY_NAMES[facts.activity]],
    ["Last commit", facts.last_commit_at ? <Day moment={facts.last_commit_at} /> : "Not known"],
    ["Declared status", STATUS_NAMES[project.declared_status]],
  ];

  return (
    <dl className="mt-4 flex flex-wrap gap-x-10 gap-y-3">
      {entries.map(([name, value]) => (
        <div key={name}>
          <dt className="text-sm text-slate-600">{name}</dt>
          <dd className="font-medium">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
