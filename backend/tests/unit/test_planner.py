import json
from typing import Any

import httpx
import pytest

from app.agents.planner import INSTRUCTIONS, Plan, Topic, plan_question, read_plan
from app.analysis.languages import LANGUAGE_OF_EXTENSION, LANGUAGE_OF_FILE_NAME
from app.llm.ollama_client import OllamaClient

QUESTION = "Which files handle user login in the Auth Service?"
INVENTORY_LANGUAGES = sorted({*LANGUAGE_OF_EXTENSION.values(), *LANGUAGE_OF_FILE_NAME.values()})


def write_plan(*topics: str, **fields: str | None) -> str:
    """Write a plan as the model does, with null in the fields that are not given."""
    empty: dict[str, Any] = {"folder": None, "language": None, "project": None, "search": None}
    return json.dumps(empty | fields | {"topics": topics})


@pytest.mark.anyio
async def test_question_becomes_a_plan_with_topics_from_the_list() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)
        assert [message["content"] for message in asked["messages"]] == [INSTRUCTIONS, QUESTION]
        assert asked["format"]["$defs"]["Topic"]["enum"] == list(Topic)
        reply = write_plan("code_search", project="Auth Service", search="Where is the login?")
        line = {"message": {"role": "assistant", "content": reply}, "done_reason": "stop"}
        return httpx.Response(200, json=line)

    transport = httpx.MockTransport(answer)
    async with OllamaClient("http://ollama.test", "qwen3:4b", transport) as ollama:
        plan = await plan_question(ollama, QUESTION)

    assert plan == Plan(
        topics=[Topic.CODE_SEARCH],
        project="Auth Service",
        language=None,
        folder=None,
        search="Where is the login?",
    )


@pytest.mark.parametrize("topic", Topic)
def test_instructions_describe_every_topic(topic: Topic) -> None:
    assert f"\n  {topic}: " in INSTRUCTIONS


def test_examples_in_the_instructions_are_plans_as_the_model_writes_them() -> None:
    examples = [line for line in INSTRUCTIONS.splitlines() if line.startswith("{")]

    assert examples
    for example in examples:
        # Ollama lets the model write the fields in alphabetical order.
        assert list(json.loads(example)) == sorted(Plan.model_fields)
        assert read_plan(example, QUESTION) == Plan.model_validate_json(example)


@pytest.mark.parametrize(
    ("written", "topics"),
    [
        (["people", "other"], ["people"]),
        (["people", "status", "people"], ["people", "status"]),
        (["other", "other"], ["other"]),
    ],
)
def test_topic_counts_once_and_other_only_on_its_own(written: list[str], topics: list[str]) -> None:
    assert read_plan(write_plan(*written), QUESTION).topics == topics


@pytest.mark.parametrize("name", ["our project", "My repo", "the project", "", None])
def test_general_words_name_no_project(name: str | None) -> None:
    assert read_plan(write_plan("people", project=name), QUESTION).project is None


@pytest.mark.parametrize("name", ["Auth Service", "the payment-service repo", "Project Falcon"])
def test_name_of_a_project_stays_as_the_question_writes_it(name: str) -> None:
    assert read_plan(write_plan("people", project=name), QUESTION).project == name


@pytest.mark.parametrize(
    ("written", "language"),
    [
        ("JS", "JavaScript"),
        (".ts", "TypeScript"),
        ("yml", "YAML"),
        ("COBOL", "COBOL"),
        (".csv", "csv"),
        *((name, name) for name in INVENTORY_LANGUAGES),
    ],
)
def test_language_gets_its_name_in_the_file_inventory(written: str, language: str) -> None:
    assert read_plan(write_plan("file_list", language=written), QUESTION).language == language


def test_folder_loses_the_slashes_around_it() -> None:
    assert read_plan(write_plan("file_list", folder="app/auth/"), QUESTION).folder == "app/auth"


def test_fields_that_no_topic_uses_are_emptied() -> None:
    written = write_plan("people", language="Python", folder="tests", search="Who wrote the tests?")

    plan = read_plan(written, QUESTION)

    assert (plan.language, plan.folder, plan.search) == (None, None, None)


def test_search_without_anything_to_look_for_takes_the_question() -> None:
    assert read_plan(write_plan("code_search"), QUESTION).search == QUESTION
