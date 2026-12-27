"""Measure how many questions with a known right plan the Planner Agent plans that way (D-60).

A question that goes on from earlier ones is first written in full by the Memory Agent (D-64).

Run from the backend folder, with PostgreSQL and Ollama running:
    uv run python -m scripts.measure_planner meera.krishnan@technova.test \
        ../evaluation/benchmark/planner_questions.jsonl
"""

import argparse
import asyncio
import time
from collections.abc import Collection
from pathlib import Path
from statistics import median

from pydantic import Field

from app.agents.memory import complete_question
from app.agents.planner import Plan, Topic, find_planned_projects, plan_question
from app.auth.access_scope import resolve_access_scope
from app.config import Settings
from app.db.repositories.chats import EarlierQuestion
from app.db.repositories.projects import list_projects
from app.retrieval.project_names import FoundProject
from scripts.measure_search import QuestionModel, QuestionsNotUsable, read_questions
from scripts.seed_demo_projects import find_person
from scripts.show_plan import FAILURES, open_planner


class PlannedQuestion(QuestionModel):
    question: str
    # What was asked before in the same chat, for a question that can go on from it (D-64).
    earlier_questions: list[EarlierQuestion] = Field(default_factory=list)
    # Each of these sets of topics is right.
    right_topics: list[set[Topic]] = Field(min_length=1)
    # The demo project that the question names in any way, or None if it names none.
    project: str | None
    # False for a name that no demo project has.
    project_exists: bool = True
    language: str | None = None
    folder: str | None = None
    # What the text to look for has to contain.
    search_words: list[str] = Field(default_factory=list)


def can_look_up(topics: Collection[Topic], names_project: bool) -> bool:
    """Say whether a plan leads to any query or search; without a project, only the search works.

    If it does not, the reply says what can be asked, whatever the topics are.
    """
    return set(topics) != {Topic.OTHER} and (names_project or Topic.CODE_SEARCH in topics)


def describe_files(asked_for: Plan | PlannedQuestion) -> str:
    return f"language {asked_for.language}, folder {asked_for.folder}"


def find_mistake(plan: Plan, projects: list[FoundProject], question: PlannedQuestion) -> str | None:
    """Name the first part of a plan that leads to a wrong answer, or return None."""
    names_project = plan.project is not None or bool(projects)
    if not can_look_up(plan.topics, names_project) and not all(
        can_look_up(topics, question.project is not None) for topics in question.right_topics
    ):
        return None
    if set(plan.topics) not in question.right_topics:
        return f"topics {', '.join(plan.topics)}"
    found = {project.project_name for project in projects}
    expected = {question.project} if question.project and question.project_exists else set()
    if found != expected or names_project != (question.project is not None):
        return f"project {plan.project}"
    # The query for files does not tell capital letters from small ones either.
    files = describe_files(plan)
    if Topic.FILE_LIST in plan.topics and files.lower() != describe_files(question).lower():
        return files
    if plan.search and any(word not in plan.search.lower() for word in question.search_words):
        return f"look for {plan.search}"
    return None


async def measure(settings: Settings, email: str, questions_file: Path) -> None:
    questions = read_questions(questions_file, PlannedQuestion)
    named = {question.project for question in questions if question.project_exists} - {None}
    mistakes, seconds = [], []
    async with open_planner(settings) as (session, ollama):
        scope = await resolve_access_scope(session, await find_person(session, email))
        visible = {project.name for project in await list_projects(session, scope)}
        if not named <= visible:
            raise QuestionsNotUsable(f"{email} may not see every project of these questions")
        for question in questions:
            started = time.perf_counter()
            in_full = question.question
            if question.earlier_questions:
                in_full = await complete_question(ollama, in_full, question.earlier_questions)
            plan = await plan_question(ollama, in_full)
            seconds.append(time.perf_counter() - started)
            projects = await find_planned_projects(session, scope, plan, in_full)
            if mistake := find_mistake(plan, projects, question):
                # A question that was complete already is printed once.
                asked = " -> ".join(dict.fromkeys([question.question, in_full]))
                mistakes.append(f"{asked}: {mistake}")
    right = len(questions) - len(mistakes)
    print(f"Right plans: {right} of {len(questions)} ({right / len(questions):.0%})")
    print(f"Time for a plan: {median(seconds):.1f} s in the middle, {max(seconds):.1f} s at most")
    for mistake in mistakes:
        print(f"Wrong: {mistake}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure the Planner with known questions.")
    parser.add_argument("email", help="who asks, for example meera.krishnan@technova.test")
    parser.add_argument("questions_file", type=Path)
    arguments = parser.parse_args()
    try:
        asyncio.run(measure(Settings(), arguments.email, arguments.questions_file))
    except (QuestionsNotUsable, *FAILURES) as error:
        raise SystemExit(f"Stopped: {error}") from None


if __name__ == "__main__":
    main()
