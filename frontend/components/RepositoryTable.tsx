import { RepositoryRow } from "@/components/RepositoryRow";
import type { RepositoryFact } from "@/lib/api/projects";

const COLUMNS = ["Repository", "Last commit", "Last push", "Last sync", "Issues", "Latest release"];

export function RepositoryTable({ repositories }: { repositories: RepositoryFact[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-3xl text-left text-sm">
        <thead className="text-slate-600">
          <tr>
            {COLUMNS.map((name) => (
              <th key={name} scope="col" className="pr-6 pb-2 font-normal whitespace-nowrap">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {repositories.map((repository) => (
            <RepositoryRow key={repository.repository_name} repository={repository} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
