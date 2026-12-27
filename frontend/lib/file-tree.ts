import type { FileFact } from "./api/projects.ts";

export type Folder = {
  name: string;
  fileCount: number;
  folders: Folder[];
  files: { name: string; language: string | null; url: string }[];
};

type FileInFolder = { path: string[]; file: FileFact };

/** Arranges files as on GitHub, in one tree for each repository. */
export function buildFileTrees(files: FileFact[]): Folder[] {
  const repositories = Map.groupBy(files, ({ evidence }) => evidence.repository_name);
  return [...repositories].map(([name, inside]) =>
    buildFolder(
      name,
      inside.map((file) => ({ path: file.evidence.place.split("/"), file })),
    ),
  );
}

function buildFolder(name: string, inside: FileInFolder[]): Folder {
  const deeper = inside.filter(({ path }) => path.length > 1);
  const folders = [...Map.groupBy(deeper, ({ path }) => path[0])].map(([folderName, files]) =>
    joinLoneFolder(
      buildFolder(
        folderName,
        files.map(({ path, file }) => ({ path: path.slice(1), file })),
      ),
    ),
  );
  const files = inside
    .filter(({ path }) => path.length === 1)
    .map(({ path: [name], file }) => ({ name, language: file.language, url: file.evidence.url }));
  return { name, fileCount: inside.length, folders, files };
}

/** Puts a folder that holds only another folder into one line with it: "src/main/java". */
function joinLoneFolder(folder: Folder): Folder {
  const [first, ...others] = folder.folders;
  const holdsOnlyIt = first && others.length === 0 && folder.files.length === 0;
  return holdsOnlyIt ? { ...first, name: `${folder.name}/${first.name}` } : folder;
}
