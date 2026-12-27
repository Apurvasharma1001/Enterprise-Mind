import Link from "next/link";

import type { Project } from "@/lib/api/projects";
import { STATUS_NAMES } from "@/lib/projects";

export function ProjectLine({ project }: { project: Project }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 py-2">
      {/* Loading ahead would ask the API for every project in the list, for the titles of the pages. */}
      <Link
        href={`/projects/${project.id}`}
        prefetch={false}
        className="text-blue-700 hover:underline"
      >
        {project.name}
      </Link>
      <span className="text-sm text-slate-600">{project.description}</span>
      <span className="text-sm text-slate-600 sm:ml-auto">
        {STATUS_NAMES[project.declared_status]}
      </span>
    </div>
  );
}
