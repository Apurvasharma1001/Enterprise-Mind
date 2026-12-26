import pytest

from app.agents.fixed_replies import (
    NO_ANSWER,
    NOT_IN_SCOPE,
    WHAT_CAN_BE_ASKED,
    WHICH_PROJECT,
    has_nothing_to_look_up,
    say_no_answer,
    write_fixed_reply,
)
from app.agents.planner import Plan, Topic
from app.agents.state import Statement
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject

SHOP = FoundProject(7, "Web Shop", "Payments", "Web Shop", [])
PORTAL = FoundProject(8, "Portal", "Platform", "Portal", [])


def plan_for(topic: Topic, project: str | None = None) -> Plan:
    return Plan(topics=[topic], project=project, language=None, folder=None, search=None)


@pytest.mark.parametrize("topic", Topic)
def test_project_that_was_named_and_not_found_gets_only_the_neutral_reply(topic: Topic) -> None:
    plan = plan_for(topic, "Web Shop")

    assert has_nothing_to_look_up(plan, [])
    assert write_fixed_reply(plan, [], [PORTAL]) == NOT_IN_SCOPE


def test_question_about_something_else_is_told_what_can_be_asked() -> None:
    plan = plan_for(Topic.OTHER)

    assert has_nothing_to_look_up(plan, [])
    assert write_fixed_reply(plan, [], [PORTAL, SHOP]) == (
        f"{WHAT_CAN_BE_ASKED} The projects in your access scope: Portal and Web Shop."
    )


def test_question_without_a_project_is_asked_for_one() -> None:
    plan = plan_for(Topic.COMPLETION)

    assert has_nothing_to_look_up(plan, [])
    assert write_fixed_reply(plan, [], []) == (
        f"{WHICH_PROJECT} There is no project in your access scope yet."
    )


def test_long_list_of_projects_is_cut_and_counted() -> None:
    projects = [FoundProject(n, f"P{n}", "Platform", f"P{n}", []) for n in range(1, 31)]

    reply = write_fixed_reply(plan_for(Topic.PEOPLE), [], projects)

    assert reply.endswith(": " + ", ".join(f"P{n}" for n in range(1, 21)) + " and 10 more.")


@pytest.mark.parametrize("topic", [topic for topic in Topic if topic is not Topic.OTHER])
def test_question_about_a_project_in_scope_is_looked_up(topic: Topic) -> None:
    assert not has_nothing_to_look_up(plan_for(topic, "Web Shop"), [SHOP])
    # The question names it in a way that only code has noticed.
    assert not has_nothing_to_look_up(plan_for(topic), [SHOP])


def test_search_does_not_need_a_project() -> None:
    assert not has_nothing_to_look_up(plan_for(Topic.CODE_SEARCH), [])


def test_missing_answer_shows_what_comes_closest() -> None:
    evidence = {
        "E1": EvidenceItem("Web Shop is active.", "/projects/7"),
        "E2": EvidenceItem("Web Shop has 0 open issues.", "/projects/7"),
    }

    assert say_no_answer(evidence) == [
        Statement(sentence=f"{NO_ANSWER} This comes closest:", sources=[]),
        Statement(sentence="Web Shop is active.", sources=["E1"]),
    ]
    assert say_no_answer({}) == [Statement(sentence=NO_ANSWER, sources=[])]
