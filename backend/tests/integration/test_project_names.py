from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, resolve_access_scope
from app.db.models import Project, Repository, Team, User
from app.retrieval.project_names import (
    FoundProject,
    find_projects,
    find_projects_in_question,
)

pytestmark = pytest.mark.anyio

type FindProjects = Callable[[AsyncSession, AccessScope, str], Awaitable[list[FoundProject]]]

SEARCHES: dict[str, FindProjects] = {
    "find_projects": find_projects,
    "find_projects_in_question": find_projects_in_question,
}


async def scope_of(session: AsyncSession, user: User) -> AccessScope:
    return await resolve_access_scope(session, user)


@pytest.mark.parametrize("find", SEARCHES.values(), ids=SEARCHES.keys())
async def test_supervisor_with_two_teams_finds_both_teams_projects_and_nothing_else(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    find: FindProjects,
) -> None:
    kavya_scope = await scope_of(session, demo_users["Kavya"])

    found = {name for name in linked_repositories if await find(session, kavya_scope, name)}

    assert found == {"Deploy Pipeline", "Payment Gateway"}


@pytest.mark.parametrize(
    "name",
    [
        "Payment Gateway",
        "payment-gateway",
        "PaymentGateway",
        "our payment_gateway project",
        "gateway-api",
        "technova/gateway-api",
    ],
)
async def test_project_is_found_by_its_name_or_its_repositorys_name_in_any_spelling(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_projects: dict[str, Project],
    linked_repositories: dict[str, Repository],
    name: str,
) -> None:
    linked_repositories["Payment Gateway"].name = "gateway-api"
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    found = await find_projects(session, vikram_scope, name)

    project_id = demo_projects["Payment Gateway"].id
    assert found == [
        FoundProject(
            project_id, "Payment Gateway", "Payments", "Payment Gateway", ["technova/gateway-api"]
        )
    ]


async def test_general_word_in_a_projects_name_can_be_left_out(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    demo_projects["Payment Gateway"].name = "Project Phoenix"
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    for name in ("Project Phoenix", "phoenix", "the Phoenix repo"):
        [found] = await find_projects(session, vikram_scope, name)
        assert (found.project_name, found.repository_names) == ("Project Phoenix", [])
    assert await find_projects(session, vikram_scope, "our project") == []


async def test_name_that_two_teams_use_finds_only_the_projects_in_scope_and_tells_them_apart(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_projects: dict[str, Project],
) -> None:
    analytics_project = Project(
        team_id=demo_teams["Analytics"].id,
        name="Payment Gateway",
        created_by=demo_users["Karan"].id,
    )
    session.add(analytics_project)
    await session.flush()

    names_found = {}
    for person in ("Rohan", "Kavya", "Karan", "Meera"):
        scope = await scope_of(session, demo_users[person])
        found = await find_projects(session, scope, "payment gateway")
        names_found[person] = [project.unique_name for project in found]

    # Kavya and Karan do not learn from the name that another team has such a project too.
    assert names_found == {
        "Rohan": [],
        "Kavya": ["Payment Gateway"],
        "Karan": ["Payment Gateway"],
        "Meera": [
            "Payment Gateway of the team Analytics",
            "Payment Gateway of the team Payments",
        ],
    }


async def test_name_with_its_team_as_an_answer_writes_it_finds_only_that_project(
    session: AsyncSession,
    demo_users: dict[str, User],
    demo_teams: dict[str, Team],
    demo_projects: dict[str, Project],
) -> None:
    analytics_project = Project(
        team_id=demo_teams["Analytics"].id,
        name="Payment Gateway",
        created_by=demo_users["Karan"].id,
    )
    session.add(analytics_project)
    await session.flush()
    meera_scope = await scope_of(session, demo_users["Meera"])
    rohan_scope = await scope_of(session, demo_users["Rohan"])

    for project in await find_projects(session, meera_scope, "payment gateway"):
        assert await find_projects(session, meera_scope, project.unique_name) == [project]
        assert await find_projects(session, rohan_scope, project.unique_name) == []
    # The same team does not make another name alike.
    assert await find_projects(session, meera_scope, "Payment Doorway of the team Payments") == []


@pytest.mark.parametrize("name", ["paymnet gateway", "Payment Gatway", "payment-gateways"])
async def test_name_with_a_typing_mistake_finds_the_project_only_for_those_who_may_see_it(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
    name: str,
) -> None:
    names_found = {}
    for person in ("Vikram", "Rohan"):
        scope = await scope_of(session, demo_users[person])
        found = await find_projects(session, scope, name)
        names_found[person] = [project.project_name for project in found]

    assert names_found == {"Vikram": ["Payment Gateway"], "Rohan": []}


async def test_part_of_a_name_finds_every_project_in_scope_that_has_it(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
) -> None:
    linked_repositories["Payment Gateway"].name = "spring-checkout-example"
    linked_repositories["Deploy Pipeline"].name = "checkout-pipeline"
    kavya_scope = await scope_of(session, demo_users["Kavya"])
    rohan_scope = await scope_of(session, demo_users["Rohan"])

    async def find_names(scope: AccessScope, name: str) -> list[str]:
        return [project.project_name for project in await find_projects(session, scope, name)]

    assert await find_names(kavya_scope, "the checkout") == ["Deploy Pipeline", "Payment Gateway"]
    assert await find_names(kavya_scope, "the checkout example") == ["Payment Gateway"]
    assert await find_names(rohan_scope, "the checkout example") == []
    # Its words are in two names of the project and not in one.
    assert await find_names(kavya_scope, "the payment example") == []


async def test_hidden_project_is_not_mistaken_for_a_visible_one_with_a_similar_name(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    demo_projects["Deploy Pipeline"].name = "Auth Service"
    demo_projects["Payment Gateway"].name = "Payment Service"
    rohan_scope = await scope_of(session, demo_users["Rohan"])

    assert await find_projects(session, rohan_scope, "Auth Service")
    assert not await find_projects(session, rohan_scope, "Payment Service")


async def test_name_as_written_counts_before_a_name_that_is_almost_the_same(
    session: AsyncSession, demo_users: dict[str, User], demo_projects: dict[str, Project]
) -> None:
    demo_projects["Deploy Pipeline"].name = "Payment Gateways"
    kavya_scope = await scope_of(session, demo_users["Kavya"])

    for name in ("payment gateway", "payment gateways"):
        [found] = await find_projects(session, kavya_scope, name)
        assert found.project_name.lower() == name


async def test_full_name_of_a_repository_does_not_find_another_one_of_its_owner(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
) -> None:
    linked_repositories["Payment Gateway"].owner = "technova-engineering"
    linked_repositories["Payment Gateway"].name = "gateway"
    vikram_scope = await scope_of(session, demo_users["Vikram"])

    assert await find_projects(session, vikram_scope, "technova-engineering/gateway")
    assert not await find_projects(session, vikram_scope, "technova-engineering/gate-api")


async def test_question_finds_the_projects_whose_whole_name_stands_in_it(
    session: AsyncSession,
    demo_users: dict[str, User],
    linked_repositories: dict[str, Repository],
) -> None:
    linked_repositories["Payment Gateway"].name = "examples"
    kavya_scope = await scope_of(session, demo_users["Kavya"])

    async def find_names(question: str) -> list[str]:
        found = await find_projects_in_question(session, kavya_scope, question)
        return [project.project_name for project in found]

    assert await find_names("Is the payment-gateway like Deploy Pipeline?") == [
        "Deploy Pipeline",
        "Payment Gateway",
    ]
    assert await find_names("Are there examples of a payment?") == []
    assert await find_names("Can we redeploy pipeline steps?") == []
