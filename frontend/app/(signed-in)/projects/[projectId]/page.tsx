import type { Metadata } from "next";

import { CompletionCard } from "@/components/CompletionCard";
import { FolderTree } from "@/components/FolderTree";
import { FoundList } from "@/components/FoundList";
import { OpenWorkCard } from "@/components/OpenWorkCard";
import { PeopleList } from "@/components/PeopleList";
import { ProjectSection } from "@/components/ProjectSection";
import { ProjectSummary } from "@/components/ProjectSummary";
import { RepositoryTable } from "@/components/RepositoryTable";
import { listTeams } from "@/lib/api/hierarchy";
import { getProject, getProjectFacts } from "@/lib/api/projects";
import { buildFileTrees } from "@/lib/file-tree";
import { countItems, groupDatasets, groupTechnologies } from "@/lib/found-items";

type Props = PageProps<"/projects/[projectId]">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { projectId } = await params;
  return { title: (await getProject(Number(projectId))).name };
}

export default async function ProjectPage({ params }: Props) {
  const projectId = Number((await params).projectId);
  const [project, facts, teams] = await Promise.all([
    getProject(projectId),
    getProjectFacts(projectId),
    listTeams(),
  ]);
  const team = teams.find(({ id }) => id === project.team_id);
  const technologies = groupTechnologies(facts);
  const datasets = groupDatasets(facts);

  return (
    <div className="max-w-5xl">
      <h1 className="text-2xl font-semibold">{project.name}</h1>
      <p className="mt-1 text-slate-600">{project.description}</p>
      <ProjectSummary project={project} team={team} facts={facts} />
      <div className="mt-8 grid items-start gap-6 lg:grid-cols-2">
        <CompletionCard facts={facts} />
        <OpenWorkCard facts={facts} />
      </div>
      <ProjectSection
        title="Repositories"
        count={facts.repositories.length}
        ifEmpty="None is linked, so nothing is known about files, commits and technologies."
      >
        <RepositoryTable repositories={facts.repositories} />
      </ProjectSection>
      <ProjectSection
        title="People"
        count={facts.people.length}
        ifEmpty="No members yet, and no commits found."
      >
        <PeopleList people={facts.people} />
      </ProjectSection>
      <ProjectSection title="Technologies" count={countItems(technologies)}>
        <FoundList groups={technologies} />
      </ProjectSection>
      <ProjectSection title="Datasets" count={countItems(datasets)}>
        <FoundList groups={datasets} />
      </ProjectSection>
      <ProjectSection title="Files" count={facts.files.length}>
        {buildFileTrees(facts.files).map((tree) => (
          <FolderTree key={tree.name} folder={tree} isOpen />
        ))}
      </ProjectSection>
    </div>
  );
}
