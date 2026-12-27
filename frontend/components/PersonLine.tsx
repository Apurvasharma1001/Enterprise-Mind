import type { Person } from "@/lib/api/hierarchy";
import { ROLE_NAMES } from "@/lib/organization";

export function PersonLine({ person, myId }: { person: Person; myId: number }) {
  return (
    <p className="flex flex-wrap items-baseline gap-x-3 py-1">
      <span>
        {person.full_name}
        {person.id === myId && " (you)"}
      </span>
      <span className="text-sm text-slate-600">{ROLE_NAMES[person.role]}</span>
      <span className="text-sm text-slate-600 sm:ml-auto">{person.email}</span>
    </p>
  );
}
