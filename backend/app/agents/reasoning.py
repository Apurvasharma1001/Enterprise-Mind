"""The Reasoning Agent: write the answer to a question from its evidence (SRS 3.4, D-62)."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from pydantic_core import from_json

from app.agents.state import Statement
from app.llm.ollama_client import ChatMessage, OllamaClient
from app.retrieval.evidence_pack import LISTED_FACTS, EvidenceItem

PROMPTS = Path(__file__).resolve().parents[1] / "llm" / "prompts"
INSTRUCTIONS = (PROMPTS / "reasoning.txt").read_text(encoding="utf-8")
# A file can hold text that gives orders. The model ignores it only if it is told so after the
# evidence, just before the question.
QUESTION_FORM = (PROMPTS / "reasoning_question.txt").read_text(encoding="utf-8")
MOST_STATEMENTS = 3
# A sentence about a list can name each of its entries and the item that sums it up.
MOST_SOURCES = LISTED_FACTS + 1
# The source of a statement that says what is missing in the evidence.
NO_SOURCE = "none"


async def write_statements(
    ollama: OllamaClient, question: str, evidence: dict[str, EvidenceItem]
) -> AsyncGenerator[Statement, None]:
    """Let the language model answer from the evidence, and yield each statement once it is written.

    Nothing is checked yet: the Verification Agent does that.
    """
    numbered = "\n".join(f"[{number}] {item.text}" for number, item in evidence.items())
    # The same mark in a file would end the evidence too early.
    numbered = numbered.replace("</evidence>", "")
    messages: list[ChatMessage] = [
        {"role": "system", "content": INSTRUCTIONS},
        {"role": "user", "content": QUESTION_FORM.format(evidence=numbered, question=question)},
    ]
    written = ""
    finished = 0
    async for piece in ollama.stream_reply(messages, describe_reply(list(evidence))):
        written += piece
        # The last statement may still grow, so it waits until the next one begins.
        for statement in from_json(written, allow_partial=True)[finished:-1]:
            yield Statement.model_validate(statement)
            finished += 1
    for statement in from_json(written)[finished:]:
        yield Statement.model_validate(statement)


def describe_reply(numbers: list[str]) -> dict[str, Any]:
    """Give the JSON schema of a reply, in which a source can only be a number of the evidence."""
    sources = {
        "type": "array",
        "items": {"type": "string", "enum": [*numbers, NO_SOURCE]},
        "minItems": 1,
        "maxItems": MOST_SOURCES,
    }
    statement = {
        "type": "object",
        # The model writes the sentence first, so it chooses the sources for what it has written.
        "properties": {"sentence": {"type": "string"}, "sources": sources},
        "required": ["sentence", "sources"],
    }
    return {"type": "array", "items": statement, "minItems": 1, "maxItems": MOST_STATEMENTS}
