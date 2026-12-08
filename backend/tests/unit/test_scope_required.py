from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import ScopeRequired
from app.db.models import ProjectStatus, Role
from app.db.repositories import hierarchy_edits, project_edits, user_edits
from app.db.repositories.hierarchy import (
    get_department,
    get_team,
    get_user,
    list_departments,
    list_supervised_team_names,
    list_teams,
    list_users,
)
from app.db.repositories.projects import (
    belongs_to_project,
    get_project,
    list_project_members,
    list_projects,
)

pytestmark = pytest.mark.anyio

# The functions are typed to take an AccessScope; passing None proves they check at run time.
NO_SCOPE: Any = None

SCOPED_CALLS: dict[str, Callable[[AsyncSession], Awaitable[object]]] = {
    "list_departments": lambda session: list_departments(session, NO_SCOPE),
    "list_teams": lambda session: list_teams(session, NO_SCOPE),
    "list_users": lambda session: list_users(session, NO_SCOPE),
    "get_department": lambda session: get_department(session, NO_SCOPE, 1),
    "get_team": lambda session: get_team(session, NO_SCOPE, 1),
    "get_user": lambda session: get_user(session, NO_SCOPE, 1),
    "list_supervised_team_names": lambda session: list_supervised_team_names(session, NO_SCOPE, 1),
    "create_department": lambda session: hierarchy_edits.create_department(
        session, NO_SCOPE, "Research"
    ),
    "rename_department": lambda session: hierarchy_edits.rename_department(
        session, NO_SCOPE, 1, "Research"
    ),
    "create_team": lambda session: hierarchy_edits.create_team(
        session, NO_SCOPE, department_id=1, name="Mobile", supervisor_id=1
    ),
    "update_team": lambda session: hierarchy_edits.update_team(
        session, NO_SCOPE, 1, {"name": "Mobile"}
    ),
    "create_user": lambda session: user_edits.create_user(
        session,
        NO_SCOPE,
        email="dev.patel@technova.test",
        full_name="Dev Patel",
        github_username=None,
        role=Role.ORG_MANAGER,
        team_id=None,
        department_id=None,
    ),
    "update_user": lambda session: user_edits.update_user(
        session, NO_SCOPE, 1, {"full_name": "Dev Patel"}
    ),
    "list_projects": lambda session: list_projects(session, NO_SCOPE),
    "get_project": lambda session: get_project(session, NO_SCOPE, 1),
    "list_project_members": lambda session: list_project_members(session, NO_SCOPE, 1),
    "belongs_to_project": lambda session: belongs_to_project(session, NO_SCOPE, 1),
    "create_project": lambda session: project_edits.create_project(
        session,
        NO_SCOPE,
        team_id=1,
        name="Search",
        description=None,
        declared_status=ProjectStatus.PLANNED,
        declared_progress=None,
    ),
    "update_project": lambda session: project_edits.update_project(
        session, NO_SCOPE, 1, {"name": "Search"}
    ),
    "add_project_member": lambda session: project_edits.add_project_member(session, NO_SCOPE, 1, 1),
    "remove_project_member": lambda session: project_edits.remove_project_member(
        session, NO_SCOPE, 1, 1
    ),
}


@pytest.mark.parametrize("call", SCOPED_CALLS.values(), ids=SCOPED_CALLS.keys())
async def test_scoped_reads_and_edits_refuse_to_run_without_a_scope(
    call: Callable[[AsyncSession], Awaitable[object]],
) -> None:
    # The session has no database, so the call must stop before it would need one.
    with pytest.raises(ScopeRequired):
        await call(AsyncSession())
