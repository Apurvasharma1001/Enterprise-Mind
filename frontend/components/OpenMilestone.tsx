import { Day } from "@/components/Day";
import { GitHubLink } from "@/components/GitHubLink";
import { LongList } from "@/components/LongList";
import type { MilestoneFact, ProjectFacts } from "@/lib/api/projects";
import { addRepository } from "@/lib/projects";

const SHOWN = 5;

type Props = { milestone: MilestoneFact; facts: ProjectFacts };

/** A milestone with the open issues that are planned for it. */
export function OpenMilestone({ milestone, facts }: Props) {
  const { repository_name, title, url, due_on } = milestone;
  const issues = facts.planned_issues.filter(
    (issue) => issue.repository_name === repository_name && issue.milestone === title,
  );

  return (
    <div className="mt-4">
      <h3 className="font-medium">
        Milestone <GitHubLink href={url}>{addRepository(title, repository_name, facts)}</GitHubLink>
      </h3>
      {due_on && (
        <p className="text-sm text-slate-600">
          Due <Day moment={due_on} />
        </p>
      )}
      <LongList
        shown={SHOWN}
        rows={issues.map((issue) => (
          <li key={issue.number} className="py-1">
            <GitHubLink href={issue.url}>{issue.title}</GitHubLink>{" "}
            <span className="text-sm text-slate-600">issue {issue.number}</span>
          </li>
        ))}
      />
    </div>
  );
}
