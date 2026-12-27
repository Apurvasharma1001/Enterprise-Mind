import type { Metadata } from "next";

import { DepartmentTree } from "@/components/DepartmentTree";
import { PersonLine } from "@/components/PersonLine";
import { getMe, listDepartments, listPeople, listTeams, type Role } from "@/lib/api/hierarchy";
import { buildOrganization } from "@/lib/organization";

export const metadata: Metadata = { title: "Organization" };

const WHAT_YOU_SEE: Record<Role, string> = {
  org_manager: "You see the whole organization.",
  department_head: "You see your department.",
  supervisor: "You see the teams that you supervise, and who manages them.",
  member: "You see your team, and who manages it.",
};

export default async function OrganizationPage() {
  const [me, departments, teams, people] = await Promise.all([
    getMe(),
    listDepartments(),
    listTeams(),
    listPeople(),
  ]);
  const organization = buildOrganization(departments, teams, people);

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold">Organization</h1>
      <p className="mt-1 mb-8 text-slate-600">{WHAT_YOU_SEE[me.role]}</p>
      {organization.orgManager && <PersonLine person={organization.orgManager} myId={me.id} />}
      {organization.departments.map((branch) => (
        <DepartmentTree key={branch.department.id} branch={branch} myId={me.id} />
      ))}
    </div>
  );
}
