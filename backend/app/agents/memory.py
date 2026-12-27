"""The Memory Agent: write a question in full that goes on from earlier ones (FR-43, D-64)."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from app.db.repositories.chats import EarlierQuestion
from app.llm.ollama_client import OllamaClient

PROMPTS = Path(__file__).resolve().parents[1] / "llm" / "prompts"
INSTRUCTIONS = (PROMPTS / "memory.txt").read_text(encoding="utf-8")
QUESTION_FORM = (PROMPTS / "memory_question.txt").read_text(encoding="utf-8")
# A long answer lists files or quotes them. What a question can mean is named at its start.
ANSWER_LENGTH = 1000


class CompleteQuestion(BaseModel):
    """What the model writes, as JSON with exactly this field."""

    complete_question: str


async def complete_question(
    ollama: OllamaClient, question: str, earlier_questions: Sequence[EarlierQuestion]
) -> str:
    """Let the language model fill in what a question leaves out, such as the project's name."""
    *older, last = earlier_questions
    # A quoted file can hold lines that look like the next question, so the answer becomes one
    # line. Without "<", the file cannot end the answer with a mark of its own either.
    last_answer = " ".join(last.answer.replace("<", "").split())
    conversation = QUESTION_FORM.format(
        older_questions="\n".join(f"- {earlier.question}" for earlier in older) or "none",
        last_question=last.question,
        last_answer=last_answer[:ANSWER_LENGTH],
        question=question,
    )
    reply = await ollama.write_reply(
        [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": conversation}],
        CompleteQuestion.model_json_schema(),
    )
    return CompleteQuestion.model_validate_json(reply).complete_question
