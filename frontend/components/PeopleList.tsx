import { Day } from "@/components/Day";
import { FactGroup } from "@/components/FactGroup";
import { LongList } from "@/components/LongList";
import type { PersonFact } from "@/lib/api/projects";
import { ROLE_NAMES } from "@/lib/organization";
import { countOf } from "@/lib/projects";

const SHOWN = 10;

export function PeopleList({ people }: { people: PersonFact[] }) {
  const groups = [
    { title: "Project members", members: people.filter((person) => person.is_declared_member) },
    { title: "Other contributors", members: people.filter((person) => !person.is_declared_member) },
  ];

  return groups
    .filter(({ members }) => members.length > 0)
    .map(({ title, members }) => (
      <FactGroup key={title} title={title}>
        <LongList
          shown={SHOWN}
          rows={members.map((person, index) => (
            <li key={index} className="flex flex-wrap items-baseline gap-x-3 py-1">
              <span>{person.name}</span>
              <span className="text-sm text-slate-600">
                {person.role && ROLE_NAMES[person.role]}
                {person.team_name && `, ${person.team_name}`}
              </span>
              <span className="text-sm text-slate-600 sm:ml-auto">
                {countOf(person.commit_count, "commit")}
                {person.last_commit_at && (
                  <>
                    , the last on <Day moment={person.last_commit_at} />
                  </>
                )}
              </span>
            </li>
          ))}
        />
      </FactGroup>
    ));
}
