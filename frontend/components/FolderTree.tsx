import { GitHubLink } from "@/components/GitHubLink";
import type { Folder } from "@/lib/file-tree";
import { countOf } from "@/lib/projects";

const NOTE = "ml-2 text-sm text-slate-600";

export function FolderTree({ folder, isOpen = false }: { folder: Folder; isOpen?: boolean }) {
  return (
    <details open={isOpen}>
      <summary className="cursor-pointer py-1">
        <span className="wrap-anywhere">{folder.name}</span>
        <span className={NOTE}>{countOf(folder.fileCount, "file")}</span>
      </summary>
      <ul className="ml-1 border-l border-slate-300 pl-5">
        {folder.folders.map((child) => (
          <li key={child.name}>
            <FolderTree folder={child} />
          </li>
        ))}
        {folder.files.map(({ name, language, url }) => (
          <li key={name} className="py-1">
            <GitHubLink href={url}>{name}</GitHubLink>
            <span className={NOTE}>{language}</span>
          </li>
        ))}
      </ul>
    </details>
  );
}
