from pathlib import Path

import pytest

from app.agents import memory, planner
from app.agents.planner import Plan, Topic
from app.retrieval.project_names import FoundProject
from scripts.measure_planner import PlannedQuestion, find_mistake
from scripts.measure_search import read_questions
from scripts.seed_demo_projects import read_projects

PROJECT_FOLDER = Path(__file__).resolve().parents[3]
BENCHMARK = PROJECT_FOLDER / "evaluation" / "benchmark"
MEASURING = [BENCHMARK / "planner_questions.jsonl", BENCHMARK / "follow_up_questions.jsonl"]
TUNING = [
    BENCHMARK / "planner_tuning_questions.jsonl",
    BENCHMARK / "follow_up_tuning_questions.jsonl",
]
AUTH_SERVICE = FoundProject(
    1, "Auth Service", "Platform", "Auth Service", ["technova/auth-service"]
)
SHOP = FoundProject(2, "Shop", "Payments", "Shop", ["technova/shop"])


def make_plan(*topics: Topic, project: str | None = "auth service", **fields: str) -> Plan:
    empty = {"language": None, "folder": None, "search": None}
    return Plan.model_validate(empty | {"topics": topics, "project": project} | fields)


def make_question(*right_topics: set[Topic], **fields: object) -> PlannedQuestion:
    expected = {"question": "?", "project": "Auth Service", "right_topics": right_topics}
    return PlannedQuestion.model_validate(expected | fields)


@pytest.mark.parametrize(
    ("plan", "projects", "question", "mistake"),
    [
        (make_plan(Topic.PEOPLE), [AUTH_SERVICE], make_question({Topic.PEOPLE}), None),
        (
            make_plan(Topic.STATUS, Topic.PEOPLE),
            [AUTH_SERVICE],
            make_question({Topic.STATUS}, {Topic.PEOPLE, Topic.STATUS}),
            None,
        ),
        (
            make_plan(Topic.PEOPLE),
            [AUTH_SERVICE],
            make_question({Topic.PEOPLE}, {Topic.CODE_SEARCH}, search_words=["login"]),
            None,
        ),
        (
            make_plan(Topic.STATUS, Topic.PEOPLE),
            [AUTH_SERVICE],
            make_question({Topic.PEOPLE}),
            "topics status, people",
        ),
        (make_plan(Topic.PEOPLE), [SHOP], make_question({Topic.PEOPLE}), "project auth service"),
        (make_plan(Topic.PEOPLE), [], make_question({Topic.PEOPLE}), "project auth service"),
        (
            make_plan(Topic.PEOPLE),
            [],
            make_question({Topic.PEOPLE}, project="Portal", project_exists=False),
            None,
        ),
        (
            make_plan(Topic.CODE_SEARCH, search="How are tokens signed?"),
            [],
            make_question({Topic.CODE_SEARCH}, project=None),
            "project auth service",
        ),
        (
            make_plan(Topic.FILE_LIST, language="python", folder="Tests"),
            [AUTH_SERVICE],
            make_question({Topic.FILE_LIST}, language="Python", folder="tests"),
            None,
        ),
        (
            make_plan(Topic.FILE_LIST, folder="tests"),
            [AUTH_SERVICE],
            make_question({Topic.FILE_LIST}, language="Python"),
            "language None, folder tests",
        ),
        (
            make_plan(Topic.CODE_SEARCH, search="Where is the password hashed?"),
            [AUTH_SERVICE],
            make_question({Topic.CODE_SEARCH}, search_words=["password", "token"]),
            "look for Where is the password hashed?",
        ),
    ],
    ids=[
        "right",
        "right with another choice",
        "right without a search",
        "one topic too many",
        "another project",
        "project not found",
        "project that does not exist",
        "project that the question does not name",
        "same files with other capitals",
        "other files",
        "another search",
    ],
)
def test_first_wrong_part_of_a_plan_is_named(
    plan: Plan, projects: list[FoundProject], question: PlannedQuestion, mistake: str | None
) -> None:
    assert find_mistake(plan, projects, question) == mistake


def test_topics_make_no_difference_when_nothing_can_be_looked_up() -> None:
    names_no_project = make_question({Topic.PEOPLE}, project=None)
    fits_no_topic = make_question({Topic.OTHER}, project=None)

    assert find_mistake(make_plan(Topic.OTHER, project=None), [], names_no_project) is None
    assert find_mistake(make_plan(Topic.PEOPLE, project=None), [], fits_no_topic) is None
    # With a project, or for a search, something is looked up although the question asks for
    # something else.
    assert find_mistake(make_plan(Topic.PEOPLE), [AUTH_SERVICE], fits_no_topic) == "topics people"
    search = make_plan(Topic.CODE_SEARCH, project=None, search="Is it sunny?")
    assert find_mistake(search, [], fits_no_topic) == "topics code_search"


@pytest.mark.parametrize("questions_file", MEASURING + TUNING, ids=lambda path: path.stem)
def test_questions_name_demo_projects_unless_they_say_otherwise(questions_file: Path) -> None:
    demo_projects = read_projects(PROJECT_FOLDER / "data" / "seed" / "projects.toml")
    names = {project.name for project in demo_projects}

    for question in read_questions(questions_file, PlannedQuestion):
        if question.project is not None:
            assert (question.project in names) == question.project_exists, question.question


def test_no_question_is_used_for_both_tuning_and_measuring() -> None:
    measuring, tuning = (
        {
            (*(earlier.question for earlier in asked.earlier_questions), asked.question)
            for questions_file in questions_files
            for asked in read_questions(questions_file, PlannedQuestion)
        }
        for questions_files in (MEASURING, TUNING)
    )

    assert not measuring & tuning


@pytest.mark.parametrize(
    "instructions", [planner.INSTRUCTIONS, memory.INSTRUCTIONS], ids=["planner", "memory"]
)
def test_instructions_name_none_of_the_demo_projects(instructions: str) -> None:
    demo_projects = read_projects(PROJECT_FOLDER / "data" / "seed" / "projects.toml")

    assert not [project.name for project in demo_projects if project.name in instructions]
