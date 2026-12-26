import pytest

from app.agents.planner import Plan, Topic
from app.retrieval.project_names import FoundProject
from scripts.show_plan import describe_plan

AUTH_SERVICE = FoundProject(
    1, "Auth Service", "Platform", "Auth Service", ["technova/auth-service"]
)


def test_plan_is_described_by_the_project_found_and_what_its_topics_use() -> None:
    plan = Plan(
        topics=[Topic.PEOPLE, Topic.CODE_SEARCH],
        project="auth service",
        language=None,
        folder=None,
        search="How does the login work?",
    )

    assert describe_plan(plan, [AUTH_SERVICE]) == [
        "Topics: people, code_search",
        "Project: Auth Service, team Platform",
        "Look for: How does the login work?",
    ]


@pytest.mark.parametrize(
    ("name", "described"),
    [("Portal", 'Project: "Portal" is not within the access scope'), (None, "Project: none named")],
)
def test_project_that_is_not_found_reads_differently_from_none(
    name: str | None, described: str
) -> None:
    plan = Plan(topics=[Topic.PEOPLE], project=name, language=None, folder=None, search=None)

    assert describe_plan(plan, []) == ["Topics: people", described]
