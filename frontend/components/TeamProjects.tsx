import { ProjectLine } from "@/components/ProjectLine";
import type { Team } from "@/lib/api/hierarchy";
import type { Project } from "@/lib/api/projects";

export function TeamProjects({ team, projects }: { team: Team; projects: Project[] }) {
  return (
    <section className="mt-6 border-t border-slate-200 pt-6">
      <h2 className="text-lg font-semibold">{team.name}</h2>
      {projects.length === 0 && <p className="py-2 text-slate-600">No projects yet.</p>}
      <ul>
        {projects.map((project) => (
          <li key={project.id}>
            <ProjectLine project={project} />
          </li>
        ))}
      </ul>
    </section>
  );
}
