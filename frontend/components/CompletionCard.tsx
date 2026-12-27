import { CompletionMeter } from "@/components/CompletionMeter";
import type { ProjectFacts } from "@/lib/api/projects";
import { describeRange, listSources } from "@/lib/projects";

export function CompletionCard({ facts }: { facts: ProjectFacts }) {
  const { percentage_range, signals } = facts.completion;

  return (
    <section className="rounded-lg border border-slate-200 p-6">
      <h2 className="text-lg font-semibold">Completion</h2>
      {percentage_range ? (
        <>
          <p className="mt-2 text-3xl font-semibold">{describeRange(percentage_range)}</p>
          <p className="mt-1 text-sm text-slate-600">
            An estimate from the signals below, not a measurement.
          </p>
        </>
      ) : (
        <p className="mt-2 text-slate-600">
          There is no estimate, because the project has no declared progress, no milestones and no
          README checklist.
        </p>
      )}
      <ul className="mt-5 space-y-5 empty:hidden">
        {signals.map((signal) => (
          <li key={signal.name}>
            <CompletionMeter signal={signal} sources={listSources(signal.name, facts)} />
          </li>
        ))}
      </ul>
    </section>
  );
}
