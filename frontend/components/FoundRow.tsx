import { GitHubLink } from "@/components/GitHubLink";
import { LongList } from "@/components/LongList";
import type { FoundItem } from "@/lib/found-items";

const SHOWN = 2;

export function FoundRow({ item }: { item: FoundItem }) {
  return (
    <li className="py-1 sm:grid sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] sm:gap-6">
      <span className="wrap-anywhere">{item.name}</span>
      <LongList
        shown={SHOWN}
        rows={item.finds.map(({ version, place, url }) => (
          <li key={url} className="text-sm">
            {version} <GitHubLink href={url}>{place}</GitHubLink>
          </li>
        ))}
      />
    </li>
  );
}
