"""Replies that code writes, for when nothing can be looked up or nothing answers (FR-44, FR-52)."""

from app.agents.planner import Plan, Topic
from app.agents.state import Statement
from app.agents.verification import quote_item
from app.agents.wording import join_first_names
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject

# Word for word the same for a project that does not exist and for one outside the scope.
NOT_IN_SCOPE = "I can't find that within your access scope."
WHAT_CAN_BE_ASKED = (
    "I can answer questions about a project: its status, how complete it is, who works on it, its"
    " technologies, datasets and files, what its code and documents say, and what it has in common"
    " with other projects."
)
WHICH_PROJECT = "I can look this up for one project at a time, so please name one."
NO_ANSWER = "I found no direct answer to this."
REST_IS_MISSING = "I found nothing about the rest of the question."
# How many projects a reply names; the rest are only counted.
LISTED_PROJECTS = 20


def has_nothing_to_look_up(plan: Plan, projects: list[FoundProject]) -> bool:
    """Say whether a plan leads to no query and no search."""
    if plan.project is not None and not projects:
        return True
    # Only a search can do without a project, because it covers everything in scope.
    return plan.topics == [Topic.OTHER] or (not projects and Topic.CODE_SEARCH not in plan.topics)


def write_fixed_reply(
    plan: Plan, projects: list[FoundProject], visible_projects: list[FoundProject]
) -> str:
    """Write the reply to a question with nothing to look up."""
    if plan.project is not None and not projects:
        return NOT_IN_SCOPE
    advice = WHAT_CAN_BE_ASKED if plan.topics == [Topic.OTHER] else WHICH_PROJECT
    return f"{advice} {name_projects(visible_projects)}"


def name_projects(projects: list[FoundProject]) -> str:
    """Say which projects a user may ask about."""
    if not projects:
        return "There is no project in your access scope yet."
    names = [project.unique_name for project in projects]
    return f"The projects in your access scope: {join_first_names(names, LISTED_PROJECTS)}."


def say_no_answer(evidence: dict[str, EvidenceItem]) -> list[Statement]:
    """Say that the evidence holds no answer, and show the first item, which comes closest."""
    if not evidence:
        return [Statement(sentence=NO_ANSWER, sources=[])]
    number, item = next(iter(evidence.items()))
    return [
        Statement(sentence=f"{NO_ANSWER} This comes closest:", sources=[]),
        quote_item(number, item),
    ]
