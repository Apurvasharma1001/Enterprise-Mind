import type { ReactElement } from "react";

/** Shows the first rows of a list and folds the rest away, unless the rest is a single row. */
export function LongList({ rows, shown }: { rows: ReactElement[]; shown: number }) {
  const visible = rows.length > shown + 1 ? rows.slice(0, shown) : rows;
  const folded = rows.slice(visible.length);

  return (
    <div>
      <ul>{visible}</ul>
      {folded.length > 0 && (
        <details>
          <summary className="cursor-pointer py-1 text-sm text-blue-700 hover:underline">
            {folded.length} more
          </summary>
          <ul>{folded}</ul>
        </details>
      )}
    </div>
  );
}
