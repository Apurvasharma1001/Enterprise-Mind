import { FactGroup } from "@/components/FactGroup";
import { FoundRow } from "@/components/FoundRow";
import { LongList } from "@/components/LongList";
import type { FoundGroup } from "@/lib/found-items";

const SHOWN = 10;

/** Technologies or datasets by their kind, each with the files that show it. */
export function FoundList({ groups }: { groups: FoundGroup[] }) {
  return groups.map(({ title, items }) => (
    <FactGroup key={title} title={title}>
      <LongList
        shown={SHOWN}
        rows={items.map((item) => (
          <FoundRow key={item.name} item={item} />
        ))}
      />
    </FactGroup>
  ));
}
