import { PersonLine } from "@/components/PersonLine";
import type { DepartmentBranch } from "@/lib/organization";

const BRANCH = "ml-1 border-l border-slate-300 pl-5";
const KIND = "ml-2 text-sm font-normal text-slate-600";

export function DepartmentTree({ branch, myId }: { branch: DepartmentBranch; myId: number }) {
  return (
    <section className="mt-6 border-t border-slate-200 pt-6">
      <h2 className="text-lg font-semibold">
        {branch.department.name} <span className={KIND}>Department</span>
      </h2>
      {branch.head && <PersonLine person={branch.head} myId={myId} />}
      <ul className={BRANCH}>
        {branch.supervisors.map(({ supervisor, teams }) => (
          <li key={supervisor.id} className="py-1">
            <PersonLine person={supervisor} myId={myId} />
            <ul className={BRANCH}>
              {teams.map(({ team, members }) => (
                <li key={team.id} className="py-2">
                  <h3 className="font-semibold">
                    {team.name} <span className={KIND}>Team</span>
                  </h3>
                  {members.map((member) => (
                    <PersonLine key={member.id} person={member} myId={myId} />
                  ))}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </section>
  );
}
