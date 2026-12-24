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
            Evidence("technova/shop", "main", "docs/Bug Report #2.yml"),
            "https://github.com/technova/shop/blob/main/docs/Bug%20Report%20%232.yml",
        ),
    ],
    ids=["repository", "file", "line", "path with a space and a #"],
)
def test_evidence_links_to_the_page_on_github_that_shows_it(evidence: Evidence, url: str) -> None:
    assert evidence.url == url
