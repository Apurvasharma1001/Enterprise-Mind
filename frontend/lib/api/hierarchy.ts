import { getAsSignedIn } from "./signed-in";

export type Role = "org_manager" | "department_head" | "supervisor" | "member";

export type Person = {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  team_id: number | null;
  department_id: number | null;
  github_username: string | null;
  is_active: boolean;
};

export type Department = {
  id: number;
  name: string;
};

export type Team = {
  id: number;
  name: string;
  department_id: number;
  supervisor_id: number;
};

export async function getMe(): Promise<Person> {
  return (await getAsSignedIn<{ user: Person }>("/api/me")).user;
}

export function listDepartments(): Promise<Department[]> {
  return getAsSignedIn("/api/departments");
}

export function listTeams(): Promise<Team[]> {
  return getAsSignedIn("/api/teams");
}

export function listPeople(): Promise<Person[]> {
  return getAsSignedIn("/api/users");
}
