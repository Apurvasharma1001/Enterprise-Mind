import assert from "node:assert/strict";
import { test } from "node:test";

import type { FileFact } from "./api/projects.ts";
import { buildFileTrees, type Folder } from "./file-tree.ts";

function file(place: string, repository_name = "technova/shop"): FileFact {
  return {
    language: null,
    evidence: { repository_name, place, url: `https://github.test/${place}` },
  };
}

/** Writes a tree as names with their children, such as ["app 2", ["main.py", "users.py"]]. */
type Outline = (string | Outline)[];
function outline(folder: Folder): Outline {
  return [
    `${folder.name} ${folder.fileCount}`,
    ...folder.folders.map(outline),
    ...folder.files.map(({ name }) => name),
  ];
}

test("files stand in their folders, with the number of files at every level", () => {
  const files = ["app/api/users.py", "app/main.py", "README.md"].map((place) => file(place));

  assert.deepEqual(buildFileTrees(files).map(outline), [
    ["technova/shop 3", ["app 2", ["api 1", "users.py"], "main.py"], "README.md"],
  ]);
});

test("folders that hold nothing but one folder share its line", () => {
  const files = ["src/main/java/Shop.java", "src/main/java/Cart.java"].map((place) => file(place));

  assert.deepEqual(buildFileTrees(files).map(outline), [
    ["technova/shop 2", ["src/main/java 2", "Shop.java", "Cart.java"]],
  ]);
});

test("each repository has a tree of its own", () => {
  const files = [file("app/main.py"), file("app/main.py", "technova/search")];

  assert.deepEqual(buildFileTrees(files).map(outline), [
    ["technova/shop 1", ["app 1", "main.py"]],
    ["technova/search 1", ["app 1", "main.py"]],
  ]);
});

test("a file keeps its language and its address", () => {
  const [tree] = buildFileTrees([{ ...file("app/main.py"), language: "Python" }]);

  assert.deepEqual(tree.folders[0].files, [
    { name: "main.py", language: "Python", url: "https://github.test/app/main.py" },
  ]);
});
