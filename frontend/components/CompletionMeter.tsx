import { GitHubLink } from "@/components/GitHubLink";
import { LongList } from "@/components/LongList";
import type { CompletionSignal } from "@/lib/api/projects";
import { describeSignal, type SourceLink } from "@/lib/projects";

const SHOWN = 3;

type Props = { signal: CompletionSignal; sources: SourceLink[] };

/** How far one signal is, with what shows it on GitHub. */
export function CompletionMeter({ signal, sources }: Props) {
  return (
    <div className="text-sm">
      <p className="flex justify-between gap-4">
        <span className="first-letter:uppercase">{signal.name}</span>
        <span className="shrink-0 tabular-nums">{describeSignal(signal)}</span>
      </p>
      <div className="my-1.5 h-2 rounded-full bg-blue-100">
        <div className="h-2 rounded-full bg-blue-700" style={{ width: `${signal.percentage}%` }} />
      </div>
      <LongList
        shown={SHOWN}
        rows={sources.map(({ text, url }, index) => (
          <li key={index}>
            <GitHubLink href={url}>{text}</GitHubLink>
          </li>
        ))}
      />
    </div>
  );
}
