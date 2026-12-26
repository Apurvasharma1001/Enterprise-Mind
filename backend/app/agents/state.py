"""What the workflow knows about a question while it is being answered (SRS 3.4, D-62)."""

from typing import TypedDict

from pydantic import BaseModel, ConfigDict

from app.agents.planner import Plan
from app.auth.access_scope import AccessScope
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject


class Statement(BaseModel):
    """A sentence of an answer, with the numbers of the evidence that shows what it says."""

    # The model sometimes begins a sentence with a space.
    model_config = ConfigDict(str_strip_whitespace=True)

    sentence: str
    # Empty for a fixed reply, which says nothing about a project.
    sources: list[str]


class AnswerState(TypedDict, total=False):
    """Each step reads what the steps before it have found, and adds its own part."""

    question: str
    scope: AccessScope
    plan: Plan
    projects: list[FoundProject]
    # Three agents collect these at the same time, so each has a field of its own.
    facts: list[list[EvidenceItem]]
    shared_items: list[list[EvidenceItem]]
    passages: list[EvidenceItem]
    evidence: dict[str, EvidenceItem]
    statements: list[Statement]
