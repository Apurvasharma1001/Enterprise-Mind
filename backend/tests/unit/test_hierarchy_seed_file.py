from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from scripts.seed_hierarchy import (
    HierarchySeed,
    SeedFileInvalid,
    find_problems,
    list_people,
    read_hierarchy,
)

DEMO_SEED_FILE = Path(__file__).resolve().parents[3] / "data" / "seed" / "hierarchy.toml"


def person(email_name: str) -> dict[str, str]:
    return {
        "full_name": email_name.replace("-", " ").title(),
        "email": f"{email_name}@example.test",
    }


def department(name: str, people_prefix: str) -> dict[str, Any]:
    supervisor = person(f"{people_prefix}-supervisor")
    return {
        "name": name,
        "head": person(f"{people_prefix}-head"),
        "supervisors": [supervisor],
        "teams": [
            {
                "name": "Platform",
                "supervisor": supervisor["email"],
                "members": [person(f"{people_prefix}-member")],
            }
        ],
    }


def hierarchy_content(*departments: dict[str, Any]) -> dict[str, Any]:
    return {
        "organization": {"name": "Example", "manager": person("manager")},
        "departments": list(departments),
    }


def problems_in(content: dict[str, Any]) -> list[str]:
    return find_problems(HierarchySeed.model_validate(content))


def test_demo_seed_file_has_phase_one_scale() -> None:
    hierarchy = read_hierarchy(DEMO_SEED_FILE)

    teams = [team for department in hierarchy.departments for team in department.teams]
    assert len(hierarchy.departments) == 2
    assert len(teams) == 4
    assert len(list_people(hierarchy)) == 12


def test_demo_seed_file_has_a_supervisor_with_two_teams() -> None:
    hierarchy = read_hierarchy(DEMO_SEED_FILE)

    supervisors = [
        team.supervisor for department in hierarchy.departments for team in department.teams
    ]
    assert max(Counter(supervisors).values()) == 2


def test_hierarchy_with_same_team_name_in_two_departments_has_no_problems() -> None:
    content = hierarchy_content(
        department("Engineering", "eng"), department("Data Science", "data")
    )

    assert problems_in(content) == []


def test_duplicate_department_is_reported() -> None:
    content = hierarchy_content(department("Engineering", "eng"), department("Engineering", "data"))

    assert problems_in(content) == ["duplicate department: Engineering"]


def test_duplicate_team_in_one_department_is_reported() -> None:
    engineering = department("Engineering", "eng")
    engineering["teams"].append(
        {"name": "Platform", "supervisor": "eng-supervisor@example.test", "members": []}
    )

    assert problems_in(hierarchy_content(engineering)) == [
        "duplicate team in Engineering: Platform"
    ]


def test_supervisor_from_another_department_is_reported() -> None:
    engineering = department("Engineering", "eng")
    engineering["teams"][0]["supervisor"] = "data-supervisor@example.test"
    content = hierarchy_content(engineering, department("Data Science", "data"))

    assert problems_in(content) == [
        "team Platform in Engineering: data-supervisor@example.test is not a supervisor there"
    ]


def test_duplicate_email_is_reported_whatever_its_case() -> None:
    engineering = department("Engineering", "eng")
    engineering["teams"][0]["members"].append(
        {"full_name": "Copy", "email": "ENG-Head@Example.test"}
    )

    assert problems_in(hierarchy_content(engineering)) == ["duplicate email: eng-head@example.test"]


def test_duplicate_github_username_is_reported_whatever_its_case() -> None:
    engineering = department("Engineering", "eng")
    engineering["head"]["github_username"] = "Asha-Dev"
    engineering["teams"][0]["members"][0]["github_username"] = "asha-dev"

    assert problems_in(hierarchy_content(engineering)) == ["duplicate GitHub username: asha-dev"]


def test_commit_email_listed_for_two_people_is_reported() -> None:
    engineering = department("Engineering", "eng")
    engineering["head"]["commit_emails"] = ["Shared@Example.test"]
    engineering["teams"][0]["members"][0]["commit_emails"] = ["shared@example.test"]

    assert problems_in(hierarchy_content(engineering)) == [
        "duplicate commit email: shared@example.test"
    ]


def test_commit_email_that_is_another_persons_sign_in_email_is_reported() -> None:
    engineering = department("Engineering", "eng")
    engineering["head"]["commit_emails"] = ["eng-head@example.test"]
    engineering["teams"][0]["members"][0]["commit_emails"] = ["eng-supervisor@example.test"]

    assert problems_in(hierarchy_content(engineering)) == [
        "commit email eng-supervisor@example.test of eng-member@example.test"
        " is another person's sign-in email"
    ]


def test_commit_email_that_is_not_an_address_is_rejected() -> None:
    engineering = department("Engineering", "eng")
    engineering["head"]["commit_emails"] = ["eng head"]

    with pytest.raises(ValidationError, match="commit_emails"):
        HierarchySeed.model_validate(hierarchy_content(engineering))


def test_github_username_with_leading_hyphen_is_rejected() -> None:
    engineering = department("Engineering", "eng")
    engineering["head"]["github_username"] = "-asha"

    with pytest.raises(ValidationError, match="github_username"):
        HierarchySeed.model_validate(hierarchy_content(engineering))


def test_misspelled_key_makes_the_file_invalid(tmp_path: Path) -> None:
    seed_file = tmp_path / "hierarchy.toml"
    seed_file.write_text(
        '[organization]\nname = "Example"\nmanager = { fullname = "A", email = "a@example.test" }\n'
    )

    with pytest.raises(SeedFileInvalid, match="fullname"):
        read_hierarchy(seed_file)


def test_every_problem_is_reported_not_just_the_first() -> None:
    engineering = department("Engineering", "eng")
    engineering["teams"][0]["supervisor"] = "nobody@example.test"
    content = hierarchy_content(engineering, department("Engineering", "data"))

    assert problems_in(content) == [
        "duplicate department: Engineering",
        "team Platform in Engineering: nobody@example.test is not a supervisor there",
    ]
