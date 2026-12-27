"""What the workflow knows about a question while it is being answered (SRS 3.4, D-62)."""

from collections.abc import Sequence
from enum import StrEnum
from typing import TypedDict

from pydantic import BaseModel, ConfigDict

from app.agents.planner import Plan
from app.auth.access_scope import AccessScope
from app.db.repositories.chats import EarlierQuestion
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_names import FoundProject


class Statement(BaseModel):
    """A sentence of an answer, with the numbers of the evidence that shows what it says."""

    # The model sometimes begins a sentence with a space.
    model_config = ConfigDict(str_strip_whitespace=True)

    sentence: str
    # Empty for a fixed reply, which says nothing about a project.
    sources: list[str]


class Verdict(StrEnum):
    """What the check decided about a statement of the model."""

    CONFIRMED = "confirmed"
    # The words of its sources take its place.
    REPLACED = "replaced"
    # It only says that something is not known.
    NO_SOURCE = "no_source"


class CheckedStatement(BaseModel):
    """A statement as the model wrote it, what the check decided, and what is shown for it."""

    written: Statement
    verdict: Verdict
    shown: list[Statement]


class AnswerState(TypedDict, total=False):
    """Each step reads what the steps before it have found, and adds its own part."""

    # If it goes on from earlier ones, the Memory Agent writes it in full.
    question: str
    earlier_questions: Sequence[EarlierQuestion]
    scope: AccessScope
    plan: Plan
    projects: list[FoundProject]
    # Three agents collect these at the same time, so each has a field of its own.
    facts: list[list[EvidenceItem]]
    shared_items: list[list[EvidenceItem]]
    passages: list[EvidenceItem]
    evidence: dict[str, EvidenceItem]
    # What the model wrote. The statements are what the user reads.
    checks: list[CheckedStatement]
    statements: list[Statement]
