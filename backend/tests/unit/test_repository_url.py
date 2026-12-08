import pytest

from app.github.repository_url import (
    InvalidRepositoryUrl,
    RepositoryReference,
    build_clone_url,
    parse_repository_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/octocat/Hello-World",
        "https://github.com/octocat/Hello-World/",
        "https://github.com/octocat/Hello-World.git",
        "  https://GitHub.com/octocat/Hello-World  ",
    ],
)
def test_repository_address_gives_owner_and_name(url: str) -> None:
    assert parse_repository_url(url) == RepositoryReference(owner="octocat", name="Hello-World")


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/octocat/Hello-World",
        "github.com/octocat/Hello-World",
        "git@github.com:octocat/Hello-World.git",
        "https://gitlab.com/octocat/Hello-World",
        "https://github.com.example.com/octocat/Hello-World",
        "https://token@github.com/octocat/Hello-World",
        "https://github.com:8443/octocat/Hello-World",
        "https://github.com/octocat",
        "https://github.com/octocat/Hello-World/tree/master",
        "https://github.com/octocat/Hello-World?tab=readme",
        "https://github.com/octocat/Hello-World#readme",
        "https://github.com/-octocat/Hello-World",
        "https://github.com/octocat/..",
        "https://github.com/octocat/Hello%20World",
    ],
)
def test_other_addresses_are_rejected(url: str) -> None:
    with pytest.raises(InvalidRepositoryUrl, match="the repository's GitHub address"):
        parse_repository_url(url)


def test_clone_url_is_built_from_owner_and_name_only() -> None:
    repository = parse_repository_url("https://github.com/octocat/Hello-World/")

    assert build_clone_url(repository) == "https://github.com/octocat/Hello-World.git"
