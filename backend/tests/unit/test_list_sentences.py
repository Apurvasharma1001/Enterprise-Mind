from datetime import UTC, datetime

import pytest

from app.agents.list_sentences import (
    describe_datasets,
    describe_files,
    describe_people,
    describe_technologies,
)
from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.db.models import Role
from app.retrieval.evidence import Evidence
from app.retrieval.evidence_pack import EvidenceItem
from app.retrieval.project_facts import DatasetFact, FileFact, PersonFact, TechnologyFact
from app.retrieval.project_names import FoundProject

SHOP, PORTAL = "technova/shop", "technova/portal"
SHOP_FILES = "https://github.com/technova/shop/blob/4f2"
PAGE = "/projects/7"
PROJECT = FoundProject(7, "Web Shop", "Payments", "Web Shop", [PORTAL, SHOP])
AUTUMN = datetime(2026, 10, 5, tzinfo=UTC)
QUESTION = "What about the web shop?"
VIKRAM = PersonFact("Vikram Singh", Role.MEMBER, "Payments", True, 9, AUTUMN, [PORTAL, SHOP])
PRIYA = PersonFact("Priya Nair", Role.MEMBER, "Payments", True, 0, None, [])
ARJUN = PersonFact("Arjun Mehta", Role.DEPARTMENT_HEAD, None, False, 1, AUTUMN, [SHOP])


def list_texts(items: list[EvidenceItem]) -> list[str]:
    return [item.text for item in items]


def author(name: str, repository_name: str) -> PersonFact:
    return PersonFact(name, None, None, False, 2, AUTUMN, [repository_name])


def library(name: str, version: str | None = None, path: str = "package.json") -> TechnologyFact:
    return TechnologyFact(name, TechnologyCategory.LIBRARY, version, Evidence(SHOP, "4f2", path))


def file_at(path: str, repository_name: str = SHOP) -> FileFact:
    return FileFact("Python", 120, Evidence(repository_name, "4f2", path))


def test_people_are_counted_and_marked_as_members_or_as_authors_of_commits() -> None:
    assert describe_people(PROJECT, [VIKRAM, PRIYA, ARJUN], QUESTION) == [
        EvidenceItem(
            "Web Shop belongs to the team Payments. It has 3 people: 2 declared members (Vikram"
            " Singh and Priya Nair) and 1 other author of commits (Arjun Mehta). Vikram Singh has"
            " the most commits: 9.",
            PAGE,
        ),
        EvidenceItem(
            "Vikram Singh (member, team Payments) is a declared member of Web Shop with 9 commits"
            " in technova/portal and technova/shop, the last on 2026-10-05.",
            PAGE,
        ),
        EvidenceItem(
            "Priya Nair (member, team Payments) is a declared member of Web Shop with 0 commits.",
            PAGE,
        ),
        EvidenceItem(
            "Arjun Mehta (department head) is not a declared member of Web Shop, but has 1 commit"
            " in technova/shop, the last on 2026-10-05.",
            "https://github.com/technova/shop/commits",
        ),
    ]


def test_all_who_have_the_most_commits_are_named_and_nobody_without_a_commit() -> None:
    octo, mona = author("Octo Cat", SHOP), author("Mona Lisa", SHOP)
    many = [author(f"Author {number}", SHOP) for number in range(12)]

    [two, *_] = list_texts(describe_people(PROJECT, [octo, ARJUN, mona], QUESTION))
    [twelve, *_] = list_texts(describe_people(PROJECT, many, QUESTION))
    [nobody, *_] = list_texts(describe_people(PROJECT, [PRIYA], QUESTION))

    assert two.endswith(" Octo Cat and Mona Lisa have the most commits: 2 each.")
    assert "Author 8, Author 9 and 2 more have the most commits: 2 each." in twelve
    assert nobody.endswith("1 declared member (Priya Nair) and no other author of commits.")


def test_person_in_the_question_is_listed_however_many_others_there_are() -> None:
    others = [author(f"Author {number}", SHOP) for number in range(39)]

    items = describe_people(PROJECT, [*others, author("Octo Cat", SHOP)], "Did Octo Cat commit?")

    assert "40 other authors of commits (" in items[0].text
    assert items[0].text.endswith(" Only some of them are listed here.")
    assert items[1].text.startswith("Octo Cat is not a declared member")
    assert len(items) == 16


def test_members_stay_in_the_list_when_the_question_names_a_repository() -> None:
    others = [author(f"Author {number}", SHOP) for number in range(40)]
    of_portal = author("Octo Cat", PORTAL)

    texts = list_texts(describe_people(PROJECT, [PRIYA, *others, of_portal], "Who wrote portal?"))

    assert texts[1].startswith("Priya Nair")
    assert texts[2].startswith("Octo Cat")


def test_technologies_are_summed_up_and_then_listed_by_file_and_category() -> None:
    technologies = [
        TechnologyFact(
            "PostgreSQL", TechnologyCategory.DATABASE, "16", Evidence(SHOP, "4f2", "compose.yml")
        ),
        TechnologyFact(
            "Express", TechnologyCategory.FRAMEWORK, "^5.1", Evidence(SHOP, "4f2", "package.json")
        ),
        TechnologyFact("CSS", TechnologyCategory.LANGUAGE, None, Evidence(SHOP, "4f2")),
        TechnologyFact("TypeScript", TechnologyCategory.LANGUAGE, None, Evidence(SHOP, "4f2")),
        library("pg"),
        library("ioredis", "^5.6"),
    ]

    assert describe_technologies(PROJECT, technologies, QUESTION) == [
        EvidenceItem(
            "Web Shop uses the languages CSS and TypeScript; the framework Express; 2 libraries;"
            " the database PostgreSQL.",
            PAGE,
        ),
        EvidenceItem(
            "Web Shop uses, according to compose.yml of technova/shop: the database PostgreSQL 16.",
            f"{SHOP_FILES}/compose.yml",
        ),
        EvidenceItem(
            "Web Shop uses, according to package.json of technova/shop: the framework Express"
            " ^5.1; the libraries pg and ioredis ^5.6.",
            f"{SHOP_FILES}/package.json",
        ),
        EvidenceItem(
            "Web Shop uses, according to GitHub's language statistics of technova/shop: the"
            " languages CSS and TypeScript.",
            "https://github.com/technova/shop",
        ),
    ]


def test_missing_manifest_is_said_so_that_no_library_is_not_taken_for_a_fact() -> None:
    language = TechnologyFact("Python", TechnologyCategory.LANGUAGE, None, Evidence(SHOP, "4f2"))

    with_language = list_texts(describe_technologies(PROJECT, [language], QUESTION))
    without_any = list_texts(describe_technologies(PROJECT, [], QUESTION))

    no_manifest = (
        "It is not known which libraries Web Shop uses, because it has no dependency manifest."
    )
    assert with_language[0] == "Web Shop uses the language Python."
    assert with_language[-1] == no_manifest
    assert without_any == ["Web Shop uses no known technology.", no_manifest]


def test_library_in_the_question_is_listed_first_out_of_many_manifests() -> None:
    technologies = [library(f"lib{number}", path=f"{number}/package.json") for number in range(40)]
    technologies.append(library("underscore", "^1.13", "demo/package.json"))

    texts = list_texts(describe_technologies(PROJECT, technologies, "Do we use underscore?"))

    assert texts[0] == "Web Shop uses 41 libraries. Only some of them are listed here."
    assert texts[1].endswith("demo/package.json of technova/shop: the library underscore ^1.13.")


def test_long_manifest_is_split_into_several_items() -> None:
    technologies = [library(f"left-pad-{number}") for number in range(60)]

    _, *entries = describe_technologies(PROJECT, technologies, QUESTION)

    assert [item.text.count("left-pad") for item in entries] == [25, 25, 10]


def test_datasets_name_every_place_and_link_to_the_first() -> None:
    kaggle = ("owner/crops", DatasetKind.KAGGLE)
    datasets = [
        DatasetFact("crops.csv", DatasetKind.LOCAL_FILE, Evidence(SHOP, "4f2", "train.py", 14)),
        DatasetFact(*kaggle, Evidence(SHOP, "4f2", "README.md", 31)),
        DatasetFact(*kaggle, Evidence(SHOP, "4f2", "load.sh", 6)),
        DatasetFact(*kaggle, Evidence(PORTAL, "9c1", "data/crops.csv.dvc")),
    ]

    assert describe_datasets(PROJECT, datasets, QUESTION) == [
        EvidenceItem(
            "Web Shop uses 2 datasets: 1 data file (crops.csv) and 1 from Kaggle (owner/crops).",
            PAGE,
        ),
        EvidenceItem(
            "Web Shop uses the dataset crops.csv (a data file), according to train.py line 14 of"
            " technova/shop.",
            f"{SHOP_FILES}/train.py?plain=1#L14",
        ),
        EvidenceItem(
            "Web Shop uses the dataset owner/crops (from Kaggle), according to README.md line 31"
            " and load.sh line 6 of technova/shop.",
            f"{SHOP_FILES}/README.md?plain=1#L31",
        ),
        EvidenceItem(
            "Web Shop uses the dataset owner/crops (from Kaggle), according to data/crops.csv.dvc"
            " of technova/portal.",
            "https://github.com/technova/portal/blob/9c1/data/crops.csv.dvc",
        ),
    ]


def test_first_sentence_names_ten_datasets_of_a_kind_and_first_those_in_the_question() -> None:
    datasets = [
        DatasetFact(name, DatasetKind.LOCAL_FILE, Evidence(SHOP, "4f2", "load.py", 3))
        for name in [*"abcdefghijk", "stock.csv"]
    ]

    summary, *_ = describe_datasets(PROJECT, datasets, "Does the web shop use its stock file?")

    assert summary.text == (
        "Web Shop uses 12 datasets: 12 data files (stock.csv, a, b, c, d, e, f, g, h, i and 2"
        " more)."
    )


def test_project_without_a_dataset_says_only_what_its_files_show() -> None:
    assert list_texts(describe_datasets(PROJECT, [], QUESTION)) == [
        "It is not known whether Web Shop uses any dataset, because its files name none."
    ]


def test_files_are_counted_and_listed_by_folder_with_a_link_to_the_folder() -> None:
    files = [
        file_at("main.py", PORTAL),
        file_at("app/login.py"),
        file_at("app/main.py"),
        file_at("app/db/session.py"),
    ]

    items = describe_files(PROJECT, files, "Python", None, "Which files has the shop repo?")

    tree = "https://github.com/technova/shop/tree/4f2"
    assert items == [
        EvidenceItem("Web Shop has 4 Python files.", PAGE),
        EvidenceItem(
            "The Python files of Web Shop in technova/shop include app/login.py and app/main.py.",
            f"{tree}/app",
        ),
        EvidenceItem(
            "The Python files of Web Shop in technova/shop include app/db/session.py.",
            f"{tree}/app/db",
        ),
        EvidenceItem(
            "The Python files of Web Shop in technova/portal include main.py.",
            "https://github.com/technova/portal/tree/4f2",
        ),
    ]


@pytest.mark.parametrize(
    ("language", "folder", "total"),
    [
        (None, None, "Web Shop has 0 files."),
        ("Go", None, "Web Shop has no file with the language or the ending Go."),
        (None, "tests", "Web Shop has 0 files in folders called tests."),
        (
            "Go",
            "tests",
            "Web Shop has no file in folders called tests with the language or the ending Go.",
        ),
    ],
)
def test_total_of_files_names_what_was_asked_for(
    language: str | None, folder: str | None, total: str
) -> None:
    assert describe_files(PROJECT, [], language, folder, QUESTION) == [EvidenceItem(total, PAGE)]
