import type { ReactNode } from "react";

/** Opens GitHub in a tab of its own, so that a fact and what shows it can stand side by side. */
export function GitHubLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="wrap-anywhere text-blue-700 hover:underline"
    >
      {children}
    </a>
  );
}
