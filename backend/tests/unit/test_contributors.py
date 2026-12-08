from datetime import UTC, datetime

import pytest

from app.analysis.contributors import FileModification, read_noreply_login, summarize_contributors
from app.github.git_history import Commit


def march(day: int) -> datetime:
    return datetime(2026, 3, day, tzinfo=UTC)


def commit(author_name: str, author_email: str, day: int, paths: list[str]) -> Commit:
    # Summing up never reads the SHA, so any unique one will do.
    return Commit(f"{day:040x}", author_name, author_email, march(day), paths)


def test_commits_are_summed_up_per_email_whatever_its_case() -> None:
    history = [
        commit("Priya Sharma", "Priya@Example.com", 3, ["app/main.py"]),
        commit("Ravi Kumar", "ravi@example.com", 2, ["README.md"]),
        commit("priya", "priya@example.com", 1, ["README.md"]),
    ]

    contributors = summarize_contributors(history, {"README.md", "app/main.py"})

    # The newest commit gives the name, and the author with the most commits comes first.
    assert [
        (contributor.git_email, contributor.git_name, contributor.commit_count)
        for contributor in contributors
    ] == [
        ("priya@example.com", "Priya Sharma", 2),
        ("ravi@example.com", "Ravi Kumar", 1),
    ]


def test_first_and_last_commit_are_the_earliest_and_latest_author_times() -> None:
    # After a rebase, the history can list an older commit above a newer one.
    history = [
        commit("Priya Sharma", "priya@example.com", 5, ["app/main.py"]),
        commit("Priya Sharma", "priya@example.com", 9, ["app/main.py"]),
        commit("Priya Sharma", "priya@example.com", 2, ["app/main.py"]),
    ]

    [priya] = summarize_contributors(history, {"app/main.py"})

    assert (priya.first_commit_at, priya.last_commit_at) == (march(2), march(9))


def test_modified_files_are_the_given_files_with_times_changed_and_last_change() -> None:
    history = [
        commit("Priya Sharma", "priya@example.com", 4, ["app/main.py", "old/report.py"]),
        commit("Priya Sharma", "priya@example.com", 1, ["README.md", "app/main.py"]),
    ]

    [priya] = summarize_contributors(history, {"README.md", "app/main.py", "app/models.py"})

    assert priya.modified_files == [
        FileModification("README.md", times=1, last_at=march(1)),
        FileModification("app/main.py", times=2, last_at=march(4)),
    ]


def test_merge_commits_count_but_change_no_files() -> None:
    history = [
        commit("Priya Sharma", "priya@example.com", 2, []),
        commit("Priya Sharma", "priya@example.com", 1, ["README.md"]),
    ]

    [priya] = summarize_contributors(history, {"README.md"})

    assert priya.commit_count == 2
    assert priya.modified_files == [FileModification("README.md", times=1, last_at=march(1))]


@pytest.mark.parametrize(
    ("email", "login"),
    [
        ("12345+priya-sharma@users.noreply.github.com", "priya-sharma"),
        ("priya-sharma@users.noreply.github.com", "priya-sharma"),
        ("priya@example.com", None),
        ("priya@users.noreply.example.com", None),
    ],
)
def test_login_is_read_from_github_noreply_addresses_only(email: str, login: str | None) -> None:
    assert read_noreply_login(email) == login


def test_contributor_with_a_noreply_address_gets_its_login_in_lower_case() -> None:
    history = [commit("Priya Sharma", "12345+Priya-Sharma@users.noreply.github.com", 1, [])]

    [priya] = summarize_contributors(history, set())

    assert priya.github_login == "priya-sharma"


def test_bots_and_workflows_are_left_out_but_github_staff_are_not() -> None:
    bot_email = "49699333+dependabot[bot]@users.noreply.github.com"
    history = [
        commit("dependabot[bot]", bot_email, 4, ["requirements.txt"]),
        commit("github-actions", "github-actions@github.com", 3, ["CHANGELOG.md"]),
        commit("GitHub Action", "action@github.com", 2, ["CHANGELOG.md"]),
        commit("Mona Octocat", "mona@github.com", 1, ["requirements.txt"]),
    ]

    contributors = summarize_contributors(history, {"CHANGELOG.md", "requirements.txt"})

    assert [contributor.git_email for contributor in contributors] == ["mona@github.com"]
