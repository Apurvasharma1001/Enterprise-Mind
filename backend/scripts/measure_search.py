"""Measure how early the search finds the answers to questions with known answers (D-56).

Run from the backend folder, with the data services and the model service running:
    uv run python -m scripts.measure_search meera.krishnan@technova.test \
        ../evaluation/benchmark/search_questions.jsonl
"""

import argparse
import asyncio
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.repositories.projects import list_repositories
from app.retrieval.vector_search import FoundChunk
from scripts.search_as_user import FAILURES, open_search
from scripts.seed_demo_projects import find_person

COUNTED_PLACES = (1, 3, 5, 10)


class QuestionsNotUsable(Exception):
    """The file is not a list of questions, or the person may see none of their repositories."""


class QuestionModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(QuestionModel):
    """Where an answer stands: a file, and words from the line that gives it."""

    path: str
    words: str


class SearchQuestion(QuestionModel):
    question: str
    repository: str
    evidence: list[Evidence] = Field(min_length=1)


def read_questions[Question: QuestionModel](
    questions_file: Path, question_type: type[Question]
) -> list[Question]:
    try:
        lines = questions_file.read_text(encoding="utf-8").splitlines()
        return [question_type.model_validate_json(line) for line in lines]
    except (OSError, ValidationError) as error:
        raise QuestionsNotUsable(str(error)) from error


def find_right_place(found: list[FoundChunk], question: SearchQuestion) -> int | None:
    """Give the place of the first chunk that holds an answer, counted from 1."""
    for place, result in enumerate(found, start=1):
        if result.repository_name == question.repository and any(
            evidence.path == result.chunk.path and evidence.words in result.chunk.text
            for evidence in question.evidence
        ):
            return place
    return None


def describe_places(places: list[int | None]) -> str:
    """Give the share of questions with a right chunk so early, and the mean of 1 / place."""
    found = [place for place in places if place is not None]
    shares = [sum(place <= limit for place in found) / len(places) for limit in COUNTED_PLACES]
    mean_reciprocal_rank = sum(1 / place for place in found) / len(places)
    return "".join(f"{share:9.0%}" for share in shares) + f"{mean_reciprocal_rank:9.2f}"


async def measure(settings: Settings, email: str, questions_file: Path) -> None:
    all_questions = read_questions(questions_file, SearchQuestion)
    limit = max(COUNTED_PLACES)
    places_before, places_after = [], []
    async with open_search(settings) as (session, chunk_search):
        scope = await resolve_access_scope(session, await find_person(session, email))
        repositories = await list_repositories(session, scope)
        visible = {f"{repository.owner}/{repository.name}" for repository in repositories}
        questions = [question for question in all_questions if question.repository in visible]
        if not questions:
            raise QuestionsNotUsable(f"{email} may not see the repositories of these questions")
        for question in questions:
            candidates = await chunk_search.find_candidates(session, scope, question.question)
            places_before.append(find_right_place(candidates[:limit], question))
            found = await chunk_search.find_chunks(session, scope, question.question, limit)
            places_after.append(find_right_place(found, question))
    print(f"{len(questions)} of {len(all_questions)} questions are about repositories in scope")
    counted = "".join(f"{place:9}" for place in COUNTED_PLACES)
    print(f"Right chunk in the first{counted}      MRR")
    print(f"Before the reranker     {describe_places(places_before)}")
    print(f"After the reranker      {describe_places(places_after)}")
    for question, place in zip(questions, places_after, strict=True):
        if place is None:
            print(f"Not found: {question.question}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the search with known questions.")
    parser.add_argument("email", help="who asks, for example meera.krishnan@technova.test")
    parser.add_argument("questions_file", type=Path)
    arguments = parser.parse_args()
    try:
        asyncio.run(measure(Settings(), arguments.email, arguments.questions_file))
    except (QuestionsNotUsable, *FAILURES) as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
