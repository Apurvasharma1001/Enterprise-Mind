from pathlib import Path

import pytest

from app.analysis.chunker import Chunk, ChunkKind
from app.github.repository_url import parse_repository_url
from app.retrieval.vector_search import FoundChunk
from scripts.demo_github import DEMO_ORGANIZATION
from scripts.demo_story import list_commit_folders
from scripts.measure_search import (
    Evidence,
    QuestionsNotUsable,
    SearchQuestion,
    describe_places,
    find_right_place,
    read_questions,
)
from scripts.seed_demo_projects import read_projects
from tests.demo_stories import DEMO_STORIES

PROJECT_FOLDER = Path(__file__).resolve().parents[3]
BENCHMARK = PROJECT_FOLDER / "evaluation" / "benchmark"
QUESTION_FILES = [
    BENCHMARK / "search_questions.jsonl",
    BENCHMARK / "search_function_questions.jsonl",
]
LOGIN_QUESTION = SearchQuestion(
    question="How does somebody log in?",
    repository="technova/shop",
    evidence=[
        Evidence(path="app/login.py", words="def log_in("),
        Evidence(path="README.md", words="## Logging in"),
    ],
)


def make_found_chunk(repository_name: str, path: str, text: str) -> FoundChunk:
    chunk = Chunk(path, None, ChunkKind.CODE, start_line=1, end_line=2, header="", text=text)
    return FoundChunk(repository_name, "1111111", chunk)


def read_newest_version(story_name: str, path: str) -> str:
    """Read a file as the last commit of a demo story that changes it leaves it."""
    versions = [folder / path for folder in list_commit_folders(DEMO_STORIES / story_name)]
    return [version for version in versions if version.exists()][-1].read_text(encoding="utf-8")


CODE = make_found_chunk("technova/shop", "app/login.py", "@app.post\ndef log_in(email):")
README = make_found_chunk("technova/shop", "README.md", "# Shop\n## Logging in")
OTHER_LINES = make_found_chunk("technova/shop", "app/login.py", "def log_out(email):")
OTHER_FILE = make_found_chunk("technova/shop", "app/main.py", "def log_in(email):")
OTHER_REPOSITORY = make_found_chunk("technova/bank", "app/login.py", "def log_in(email):")


@pytest.mark.parametrize(
    ("found", "place"),
    [
        ([CODE, README], 1),
        ([OTHER_LINES, README, CODE], 2),
        ([OTHER_FILE, OTHER_REPOSITORY, OTHER_LINES, CODE], 4),
        ([OTHER_FILE, OTHER_REPOSITORY, OTHER_LINES], None),
        ([], None),
    ],
)
def test_right_place_is_the_first_chunk_that_holds_an_answer(
    found: list[FoundChunk], place: int | None
) -> None:
    assert find_right_place(found, LOGIN_QUESTION) == place


def test_questions_without_a_right_chunk_count_in_the_shares_and_the_mean() -> None:
    assert describe_places([1, 3, None, 10]).split() == ["25%", "50%", "50%", "75%", "0.36"]


@pytest.mark.parametrize(
    ("line", "reported"),
    [
        ('{"question": "Who?", "repository": "technova/shop", "evidence": []}', "evidence"),
        ('{"question": "Who?", "repo": "technova/shop"}', "repo"),
        ("", "JSON"),
    ],
    ids=["no answer", "misspelled key", "empty line"],
)
def test_wrong_line_makes_the_question_file_unusable(
    tmp_path: Path, line: str, reported: str
) -> None:
    questions_file = tmp_path / "questions.jsonl"
    questions_file.write_text(f"{LOGIN_QUESTION.model_dump_json()}\n{line}\n")

    with pytest.raises(QuestionsNotUsable, match=reported):
        read_questions(questions_file, SearchQuestion)


@pytest.mark.parametrize("questions_file", QUESTION_FILES, ids=lambda path: path.stem)
def test_benchmark_questions_are_about_repositories_of_the_demo_projects(
    questions_file: Path,
) -> None:
    demo_projects = read_projects(PROJECT_FOLDER / "data" / "seed" / "projects.toml")
    linked = {
        parse_repository_url(url).full_name
        for project in demo_projects
        for url in project.repositories
    }

    questions = read_questions(questions_file, SearchQuestion)
    assert {question.repository for question in questions} <= linked


@pytest.mark.parametrize("questions_file", QUESTION_FILES, ids=lambda path: path.stem)
def test_answers_of_benchmark_questions_stand_in_the_demo_stories(questions_file: Path) -> None:
    for question in read_questions(questions_file, SearchQuestion):
        owner, name = question.repository.split("/")
        if owner == DEMO_ORGANIZATION:
            for evidence in question.evidence:
                assert evidence.words in read_newest_version(name, evidence.path), question.question
