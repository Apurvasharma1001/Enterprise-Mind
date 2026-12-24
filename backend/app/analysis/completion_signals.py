"""Read the signals of a project's completion that its files hold (FR-33, D-57)."""

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.analysis.outline import skip_code_blocks

# GitHub shows a list item that starts with "[ ]" or "[x]" as a box, empty or ticked.
CHECKLIST_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s+\[([ xX])\]\s+(.*\S)")


@dataclass(frozen=True)
class ChecklistItem:
    """An item such as "- [x] Partial refunds" in a README, with its line."""

    path: str
    line: int
    text: str
    is_done: bool


def read_readme_checklist(clone_path: Path, file_paths: list[str]) -> list[ChecklistItem]:
    """Read the checklist items of the README that describes the whole repository."""
    items = []
    for path in file_paths:
        if is_main_readme(path):
            text = (clone_path / path).read_text(encoding="utf-8-sig", errors="replace")
            items += find_checklist_items(path, text)
    return items


def is_main_readme(path: str) -> bool:
    """Tell whether a path is the README in the repository's top folder."""
    # A README in another folder describes that folder, and README.hi.md repeats README.md in
    # another language, so its items would count twice.
    return "/" not in path and PurePosixPath(path.lower()).stem == "readme"


def find_checklist_items(path: str, text: str) -> list[ChecklistItem]:
    """Find the checklist items of a Markdown text, leaving out examples in code blocks."""
    items = []
    for row, line in skip_code_blocks(text.split("\n")):
        if item := CHECKLIST_ITEM.match(line):
            items.append(ChecklistItem(path, row + 1, item[2], is_done=item[1] != " "))
    return items
