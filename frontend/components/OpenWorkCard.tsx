import { GitHubLink } from "@/components/GitHubLink";
import { LongList } from "@/components/LongList";
import { OpenMilestone } from "@/components/OpenMilestone";
import type { ProjectFacts } from "@/lib/api/projects";

const SHOWN = 5;

export function OpenWorkCard({ facts }: { facts: ProjectFacts }) {
  const milestones = facts.milestones.filter((milestone) => milestone.is_open);
  const checklistItems = facts.checklist_items.filter((item) => !item.is_done);

  return (
    <section className="rounded-lg border border-slate-200 p-6">
      <h2 className="text-lg font-semibold">Still to do</h2>
      {milestones.length + checklistItems.length === 0 && (
        <p className="mt-2 text-slate-600">No milestone or README checklist item is open.</p>
      )}
      {milestones.map((milestone) => (
        <OpenMilestone
          key={milestone.repository_name + milestone.title}
          milestone={milestone}
          facts={facts}
        />
      ))}
      {checklistItems.length > 0 && (
        <div className="mt-4">
          <h3 className="font-medium">README checklist</h3>
          <LongList
            shown={SHOWN}
            rows={checklistItems.map(({ text, evidence }) => (
              <li key={evidence.url} className="py-1">
                <GitHubLink href={evidence.url}>{text}</GitHubLink>
              </li>
            ))}
          />
        </div>
      )}
    </section>
  );
}
