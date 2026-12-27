import type { Metadata } from "next";

import { TeamProjects } from "@/components/TeamProjects";
import { listTeams } from "@/lib/api/hierarchy";
import { listProjects } from "@/lib/api/projects";

export const metadata: Metadata = { title: "Projects" };

export default async function ProjectsPage() {
  const [projects, teams] = await Promise.all([listProjects(), listTeams()]);

  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-semibold">Projects</h1>
      <p className="mt-1 mb-8 text-slate-600">
        The projects of the teams that you see, with the status that their people declare.
      </p>
      {teams.map((team) => (
        <TeamProjects
          key={team.id}
          team={team}
          projects={projects.filter((project) => project.team_id === team.id)}
        />
      ))}
    </div>
  );
}
