import type { ReactNode } from "react";

type Props = { title: string; count: number; ifEmpty?: string; children: ReactNode };

export function ProjectSection({ title, count, ifEmpty = "None found.", children }: Props) {
  return (
    <section className="mt-10">
      <h2 className="mb-3 text-lg font-semibold">
        {title} <span className="ml-1 font-normal text-slate-600">{count}</span>
      </h2>
      {count === 0 ? <p className="text-slate-600">{ifEmpty}</p> : children}
    </section>
  );
}
