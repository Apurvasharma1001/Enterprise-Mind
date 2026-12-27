import { Day } from "@/components/Day";
import { GitHubLink } from "@/components/GitHubLink";
import type { RepositoryFact } from "@/lib/api/projects";

const CELL = "py-3 pr-6 align-top";

export function RepositoryRow({ repository }: { repository: RepositoryFact }) {
  const { url, last_commit_at, pushed_at, last_synced_at, latest_release } = repository;

  return (
    <tr className="border-t border-slate-200">
      <th scope="row" className={`${CELL} font-normal`}>
        <GitHubLink href={url}>{repository.repository_name}</GitHubLink>
        {repository.is_archived && <p className="text-slate-600">Archived on GitHub</p>}
      </th>
      {last_synced_at ? (
        <>
          <td className={CELL}>{last_commit_at && <Day moment={last_commit_at} />}</td>
          <td className={CELL}>{pushed_at && <Day moment={pushed_at} />}</td>
          <td className={CELL}>
            <Day moment={last_synced_at} />
          </td>
          <td className={`${CELL} whitespace-nowrap`}>
            <GitHubLink href={`${url}/issues`}>
              {repository.open_issues} open, {repository.closed_issues} closed
            </GitHubLink>
          </td>
          <td className={CELL}>
            {latest_release ? (
              <GitHubLink href={`${url}/releases`}>{latest_release}</GitHubLink>
            ) : (
              "None"
            )}
          </td>
        </>
      ) : (
        <td colSpan={5} className={`${CELL} text-slate-600`}>
          Not synced yet, so nothing is known about its files, commits and technologies.
        </td>
      )}
    </tr>
  );
}
