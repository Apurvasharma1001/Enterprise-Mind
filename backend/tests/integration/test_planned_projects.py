import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner import Plan, Topic, find_planned_projects
from app.auth.access_scope import resolve_access_scope
from app.db.models import Project, User

pytestmark = pytest.mark.anyio


def plan_for(project: str | None) -> Plan:
    return Plan(topics=[Topic.PEOPLE], project=project, language=None, folder=None, search=None)


async def test_plan_that_overlooks_the_project_still_finds_it_in_the_question(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    vikram_scope = await resolve_access_scope(session, demo_users["Vikram"])
    question = "What do the Payment Gateway and other projects have in common?"

    [found] = await find_planned_projects(session, vikram_scope, plan_for(None), question)

    assert found.project_name == "Payment Gateway"


async def test_plan_that_names_a_hidden_project_finds_no_other_one(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    rohan_scope = await resolve_access_scope(session, demo_users["Rohan"])
    question = "Does the Payment Gateway use the same libraries as the Deploy Pipeline?"

    found = await find_planned_projects(session, rohan_scope, plan_for("Payment Gateway"), question)

    assert found == []
