import pytest

from app.auth.access_scope import AccessScope
from app.auth.edit_rights import can_manage_department, can_manage_position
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
