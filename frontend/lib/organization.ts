import type { Department, Person, Role, Team } from "./api/hierarchy.ts";

export type TeamBranch = { team: Team; members: Person[] };
export type SupervisorBranch = { supervisor: Person; teams: TeamBranch[] };
export type DepartmentBranch = {
  department: Department;
  head: Person | undefined;
  supervisors: SupervisorBranch[];
};
export type Organization = { orgManager: Person | undefined; departments: DepartmentBranch[] };

export const ROLE_NAMES: Record<Role, string> = {
  org_manager: "Org Manager",
  department_head: "Department Head",
  supervisor: "Supervisor",
  member: "Member",
};

/** Arranges the lists of the API as the hierarchy of today, so without deactivated people. */
export function buildOrganization(
  departments: Department[],
  teams: Team[],
  people: Person[],
): Organization {
  const active = people.filter((person) => person.is_active);

  const buildTeams = (supervisor: Person): TeamBranch[] =>
    teams
      .filter((team) => team.supervisor_id === supervisor.id)
      .map((team) => ({ team, members: active.filter((person) => person.team_id === team.id) }));

  return {
    orgManager: active.find((person) => person.role === "org_manager"),
    departments: departments.map((department) => {
      const managers = active.filter((person) => person.department_id === department.id);
      return {
        department,
        head: managers.find((person) => person.role === "department_head"),
        supervisors: managers
          .filter((person) => person.role === "supervisor")
          .map((supervisor) => ({ supervisor, teams: buildTeams(supervisor) })),
      };
    }),
  };
}

/** Names a person's role and place, such as "Member, Platform". */
export function describePosition(person: Person, departments: Department[], teams: Team[]): string {
  const place =
    teams.find((team) => team.id === person.team_id) ??
    departments.find((department) => department.id === person.department_id);
  return place ? `${ROLE_NAMES[person.role]}, ${place.name}` : ROLE_NAMES[person.role];
}
