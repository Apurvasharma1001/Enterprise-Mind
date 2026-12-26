"""The Planner Agent: turn a question into a plan of what to look up (SRS 3.4, D-60).

The language model only says what a question asks about. Code decides which fixed query or search
answers that, so the model never writes SQL or Cypher.
"""

from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.languages import detect_language
from app.auth.access_scope import AccessScope
from app.llm.ollama_client import OllamaClient
from app.retrieval.project_names import (
    FoundProject,
    find_projects,
    find_projects_in_question,
    normalize_name,
)

INSTRUCTIONS_FILE = Path(__file__).resolve().parents[1] / "llm" / "prompts" / "planner.txt"
INSTRUCTIONS = INSTRUCTIONS_FILE.read_text(encoding="utf-8")


class Topic(StrEnum):
    """What a question can ask about; the instructions describe each topic for the model."""

    STATUS = "status"
    COMPLETION = "completion"
    PEOPLE = "people"
    TECHNOLOGIES = "technologies"
    DATASETS = "datasets"
    FILE_LIST = "file_list"
    CODE_SEARCH = "code_search"
    SHARED = "shared"
    # Nothing that can be looked up, so the reply says what can be asked.
    OTHER = "other"


class Plan(BaseModel):
    """What to look up for a question. The model writes it as JSON with exactly these fields."""

    topics: Annotated[list[Topic], Field(min_length=1, max_length=3)]
    # As the question writes it, or None if it names no project.
    project: str | None
    # Which files to list, only for the topic FILE_LIST.
    language: str | None
    folder: str | None
    # What to look for, only for the topic CODE_SEARCH.
    search: str | None


async def plan_question(ollama: OllamaClient, question: str) -> Plan:
    """Let the language model say what a question asks about, and check what it wrote."""
    reply = await ollama.write_reply(
        [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": question}],
        Plan.model_json_schema(),
    )
    return read_plan(reply, question)


def read_plan(reply: str, question: str) -> Plan:
    """Read the model's JSON, and put right what the schema cannot rule out."""
    written = Plan.model_validate_json(reply)
    topics = [topic for topic in dict.fromkeys(written.topics) if topic is not Topic.OTHER]
    lists_files = Topic.FILE_LIST in topics
    return Plan(
        topics=topics or [Topic.OTHER],
        # "Our project" names none.
        project=written.project if normalize_name(written.project or "") else None,
        language=name_language(written.language) if lists_files and written.language else None,
        folder=written.folder.strip("/") if lists_files and written.folder else None,
        # The model often fills this in for other topics too.
        search=(written.search or question) if Topic.CODE_SEARCH in topics else None,
    )


def name_language(written: str) -> str:
    """Name a language as the file inventory does: "JavaScript" for "JS" or ".js"."""
    return detect_language(f"file.{written}") or written.lstrip(".")


async def find_planned_projects(
    session: AsyncSession, scope: AccessScope, plan: Plan, question: str
) -> list[FoundProject]:
    """Find the projects in scope that the plan names, or the question if the plan names none.

    When the plan names a project and nothing is found, it does not exist or the user may not see
    it. The result does not tell which (FR-52).
    """
    if plan.project is None:
        return await find_projects_in_question(session, scope, question)
    return await find_projects(session, scope, plan.project)
