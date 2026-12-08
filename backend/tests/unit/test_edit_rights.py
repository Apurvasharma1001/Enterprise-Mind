import pytest

from app.auth.access_scope import AccessScope
from app.auth.edit_rights import can_edit_project, can_manage_department, can_manage_position
from app.db.models import Role

# Made-up ids shaped like the demo hierarchy: Engineering holds Platform and Payments, and Data
# Science holds Analytics.
ENGINEERING, DATA_SCIENCE = 1, 2
PLATFORM, PAYMENTS, ANALYTICS = 11, 12, 21


def build_scope(role: Role, team_ids: set[int], department_ids: set[int]) -> AccessScope:
    return AccessScope(
        user_id=100,
        role=role,
        team_ids=frozenset(team_ids),
        department_ids=frozenset(department_ids),
    )


ORG_MANAGER = build_scope(
    Role.ORG_MANAGER, {PLATFORM, PAYMENTS, ANALYTICS}, {ENGINEERING, DATA_SCIENCE}
)
ENGINEERING_HEAD = build_scope(Role.DEPARTMENT_HEAD, {PLATFORM, PAYMENTS}, {ENGINEERING})
SUPERVISOR_OF_TWO_TEAMS = build_scope(Role.SUPERVISOR, {PLATFORM, PAYMENTS}, {ENGINEERING})
PLATFORM_MEMBER = build_scope(Role.MEMBER, {PLATFORM}, {ENGINEERING})


@pytest.mark.parametrize(
    ("scope", "role", "team_id", "department_id", "allowed"),
    [
        pytest.param(ORG_MANAGER, Role.DEPARTMENT_HEAD, None, DATA_SCIENCE, True, id="om-head"),
        pytest.param(ORG_MANAGER, Role.MEMBER, ANALYTICS, None, True, id="om-member"),
        pytest.param(
            ENGINEERING_HEAD, Role.DEPARTMENT_HEAD, None, ENGINEERING, False, id="head-head"
        ),
        pytest.param(
            ENGINEERING_HEAD, Role.SUPERVISOR, None, ENGINEERING, True, id="head-supervisor"
        ),
        pytest.param(
            ENGINEERING_HEAD, Role.SUPERVISOR, None, DATA_SCIENCE, False, id="head-other-supervisor"
        ),
        pytest.param(ENGINEERING_HEAD, Role.MEMBER, PAYMENTS, None, True, id="head-member"),
        pytest.param(ENGINEERING_HEAD, Role.MEMBER, ANALYTICS, None, False, id="head-other-member"),
        pytest.param(
            SUPERVISOR_OF_TWO_TEAMS, Role.MEMBER, PAYMENTS, None, True, id="supervisor-member"
        ),
        pytest.param(
            SUPERVISOR_OF_TWO_TEAMS,
            Role.MEMBER,
            ANALYTICS,
            None,
            False,
            id="supervisor-other-member",
        ),
        pytest.param(
            SUPERVISOR_OF_TWO_TEAMS,
            Role.SUPERVISOR,
            None,
            ENGINEERING,
            False,
            id="supervisor-supervisor",
        ),
        pytest.param(PLATFORM_MEMBER, Role.MEMBER, PLATFORM, None, False, id="member-member"),
    ],
)
def test_each_role_manages_only_the_positions_below_it_in_scope(
    scope: AccessScope, role: Role, team_id: int | None, department_id: int | None, allowed: bool
) -> None:
    assert can_manage_position(scope, role, team_id, department_id) is allowed


def test_teams_belong_to_the_org_manager_and_the_head_of_their_department() -> None:
    assert can_manage_department(ORG_MANAGER, DATA_SCIENCE)
    assert can_manage_department(ENGINEERING_HEAD, ENGINEERING)
    assert not can_manage_department(ENGINEERING_HEAD, DATA_SCIENCE)
    assert not can_manage_department(SUPERVISOR_OF_TWO_TEAMS, ENGINEERING)


@pytest.mark.parametrize(
    ("scope", "team_id", "is_project_member", "allowed"),
    [
        pytest.param(PLATFORM_MEMBER, PLATFORM, True, True, id="project-member"),
        pytest.param(PLATFORM_MEMBER, PLATFORM, False, False, id="team-member-off-the-project"),
        pytest.param(PLATFORM_MEMBER, PAYMENTS, True, False, id="member-of-another-team"),
        pytest.param(SUPERVISOR_OF_TWO_TEAMS, PAYMENTS, False, True, id="supervisor"),
        pytest.param(SUPERVISOR_OF_TWO_TEAMS, ANALYTICS, False, False, id="supervisor-other-team"),
        pytest.param(ENGINEERING_HEAD, PLATFORM, False, True, id="head"),
        pytest.param(ENGINEERING_HEAD, ANALYTICS, False, False, id="head-other-department"),
        pytest.param(ORG_MANAGER, ANALYTICS, False, True, id="org-manager"),
    ],
)
def test_projects_are_changed_by_their_members_and_their_team_managers(
    scope: AccessScope, team_id: int, is_project_member: bool, allowed: bool
) -> None:
    assert can_edit_project(scope, team_id, is_project_member) is allowed
