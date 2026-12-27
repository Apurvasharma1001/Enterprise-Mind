import type { ReactNode } from "react";

/** A heading with its rows beside it, or below it in a narrow window. */
export function FactGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="border-t border-slate-200 py-4 md:grid md:grid-cols-[11rem_minmax(0,1fr)] md:gap-6">
      <h3 className="py-1 font-medium">{title}</h3>
      {children}
    </div>
  );
}
