from pathlib import Path

import pytest

from app.analysis.completion_signals import (
    ChecklistItem,
    find_checklist_items,
    read_readme_checklist,
)
from tests.git_repositories import write_file

README = """# Payment service

Records card payments.

## Progress

- [x] Partial refunds
- [ ] Idempotency keys on `POST /payments`
"""


def test_checklist_items_keep_their_text_line_and_state(tmp_path: Path) -> None:
    write_file(tmp_path / "README.md", README)

    assert read_readme_checklist(tmp_path, ["README.md", "app/main.py"]) == [
        ChecklistItem("README.md", 7, "Partial refunds", is_done=True),
        ChecklistItem("README.md", 8, "Idempotency keys on `POST /payments`", is_done=False),
    ]


@pytest.mark.parametrize(
    "line",
    ["* [x] Refunds", "+ [X] Refunds", "1. [x] Refunds", "2) [x] Refunds", "    - [x] Refunds "],
)
def test_every_kind_of_list_can_hold_checklist_items(line: str) -> None:
    items = find_checklist_items("README.md", line)

    assert [(item.text, item.is_done) for item in items] == [("Refunds", True)]


@pytest.mark.parametrize(
    "line",
    ["[x] Refunds", "- [x](refunds.md)", "- [] Refunds", "- [y] Refunds", "- [x]", "- Refunds [x]"],
)
def test_lines_that_github_shows_without_a_box_are_not_items(line: str) -> None:
    assert find_checklist_items("README.md", line) == []


def test_example_in_a_code_block_is_not_an_item() -> None:
    text = "```markdown\n- [ ] Describe the change\n```\n- [ ] Refunds"

    assert [item.line for item in find_checklist_items("README.md", text)] == [4]


@pytest.mark.parametrize("path", ["docs/README.md", "README.hi.md", "CONTRIBUTING.md"])
def test_only_the_main_readme_counts(tmp_path: Path, path: str) -> None:
    write_file(tmp_path / path, README)

    assert read_readme_checklist(tmp_path, [path]) == []


def test_byte_order_mark_and_windows_line_endings_do_not_matter(tmp_path: Path) -> None:
    (tmp_path / "readme.md").write_bytes(b"\xef\xbb\xbf- [x] Refunds\r\n- [ ] Reports\r\n")

    items = read_readme_checklist(tmp_path, ["readme.md"])

    assert [(item.line, item.text, item.is_done) for item in items] == [
        (1, "Refunds", True),
        (2, "Reports", False),
    ]
