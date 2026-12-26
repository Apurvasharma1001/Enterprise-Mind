import pytest

from app.retrieval.evidence import Evidence


@pytest.mark.parametrize(
    ("evidence", "url"),
    [
        (Evidence("technova/shop", "4f2a9c1"), "https://github.com/technova/shop"),
        (
            Evidence("technova/shop", "4f2a9c1", "app/main.py"),
            "https://github.com/technova/shop/blob/4f2a9c1/app/main.py",
        ),
        (
            Evidence("technova/shop", "4f2a9c1", "README.md", 26),
            "https://github.com/technova/shop/blob/4f2a9c1/README.md?plain=1#L26",
        ),
        (
            Evidence("technova/shop", "4f2a9c1", "app/main.py", 20, 34),
            "https://github.com/technova/shop/blob/4f2a9c1/app/main.py?plain=1#L20-L34",
        ),
        (
            Evidence("technova/shop", "main", "docs/Bug Report #2.yml"),
            "https://github.com/technova/shop/blob/main/docs/Bug%20Report%20%232.yml",
        ),
    ],
    ids=["repository", "file", "line", "lines", "path with a space and a #"],
)
def test_evidence_links_to_the_page_on_github_that_shows_it(evidence: Evidence, url: str) -> None:
    assert evidence.url == url


@pytest.mark.parametrize(
    ("evidence", "place"),
    [
        (Evidence("technova/shop", "4f2"), "GitHub's language statistics"),
        (Evidence("technova/shop", "4f2", "app/main.py"), "app/main.py"),
        (Evidence("technova/shop", "4f2", "README.md", 26), "README.md line 26"),
        (Evidence("technova/shop", "4f2", "app/main.py", 20, 34), "app/main.py lines 20 to 34"),
    ],
)
def test_evidence_names_its_place_in_words(evidence: Evidence, place: str) -> None:
    assert evidence.place == place


@pytest.mark.parametrize(
    ("path", "folder"), [("app/db/session.py", "4f2/app/db"), ("README.md", "4f2")]
)
def test_file_links_to_the_page_of_its_folder(path: str, folder: str) -> None:
    evidence = Evidence("technova/shop", "4f2", path)

    assert evidence.folder_url == f"https://github.com/technova/shop/tree/{folder}"
