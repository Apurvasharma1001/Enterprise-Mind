import assert from "node:assert/strict";
import { test } from "node:test";

import type { Person, Role } from "./api/hierarchy.ts";
import { buildOrganization, describePosition } from "./organization.ts";

const ENGINEERING = { id: 1, name: "Engineering" };
const DATA_SCIENCE = { id: 2, name: "Data Science" };
const PLATFORM = { id: 10, name: "Platform", department_id: 1, supervisor_id: 102 };
const PAYMENTS = { id: 11, name: "Payments", department_id: 1, supervisor_id: 102 };
const ANALYTICS = { id: 12, name: "Analytics", department_id: 2, supervisor_id: 104 };

function person(id: number, full_name: string, role: Role, details: Partial<Person>): Person {
  return {
    id,
    full_name,
    role,
    email: `${id}@technova.test`,
    team_id: null,
    department_id: null,
    github_username: null,
    is_active: true,
    ...details,
  };
}

const MEERA = person(100, "Meera", "org_manager", {});
const ARJUN = person(101, "Arjun", "department_head", { department_id: 1 });
const KAVYA = person(102, "Kavya", "supervisor", { department_id: 1 });
const NISHA = person(103, "Nisha", "department_head", { department_id: 2 });
const RAHUL = person(104, "Rahul", "supervisor", { department_id: 2 });
const ROHAN = person(105, "Rohan", "member", { team_id: 10 });
const VIKRAM = person(106, "Vikram", "member", { team_id: 11 });
const KARAN = person(107, "Karan", "member", { team_id: 12 });

test("each team stands under its supervisor, and each supervisor in their department", () => {
  const organization = buildOrganization(
    [DATA_SCIENCE, ENGINEERING],
    [ANALYTICS, PAYMENTS, PLATFORM],
    [MEERA, ARJUN, KAVYA, NISHA, RAHUL, ROHAN, VIKRAM, KARAN],
  );

  assert.deepEqual(organization, {
    orgManager: MEERA,
    departments: [
      {
        department: DATA_SCIENCE,
        head: NISHA,
        supervisors: [{ supervisor: RAHUL, teams: [{ team: ANALYTICS, members: [KARAN] }] }],
      },
      {
        department: ENGINEERING,
        head: ARJUN,
        supervisors: [
          {
            supervisor: KAVYA,
            teams: [
              { team: PAYMENTS, members: [VIKRAM] },
              { team: PLATFORM, members: [ROHAN] },
            ],
          },
        ],
      },
    ],
  });
});

test("people who have been deactivated are left out", () => {
  const formerHead = person(108, "Aarav", "department_head", {
    department_id: 1,
    is_active: false,
  });
  const formerMember = person(109, "Isha", "member", { team_id: 10, is_active: false });

  const { departments } = buildOrganization(
    [ENGINEERING],
    [PLATFORM],
    [formerHead, ARJUN, KAVYA, formerMember, ROHAN],
  );

  assert.equal(departments[0].head, ARJUN);
  assert.deepEqual(departments[0].supervisors[0].teams[0].members, [ROHAN]);
});

test("a supervisor who has no team yet is shown without one", () => {
  const { departments } = buildOrganization([ENGINEERING], [], [ARJUN, KAVYA]);

  assert.deepEqual(departments[0].supervisors, [{ supervisor: KAVYA, teams: [] }]);
});

test("a position names the team of a member and the department of a manager", () => {
  const describe = (someone: Person) =>
    describePosition(someone, [DATA_SCIENCE, ENGINEERING], [ANALYTICS, PLATFORM]);

  assert.equal(describe(ROHAN), "Member, Platform");
  assert.equal(describe(KAVYA), "Supervisor, Engineering");
  assert.equal(describe(NISHA), "Department Head, Data Science");
  assert.equal(describe(MEERA), "Org Manager");
});
