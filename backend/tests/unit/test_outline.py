import json
from pathlib import Path

import pytest

from app.analysis.languages import detect_language
from app.analysis.outline import Part, find_code_parts, find_headings, read_notebook

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "chunks"


def find_parts_of_fixture(path: str) -> list[Part]:
    text = (FIXTURES / f"{path}.fixture").read_text(encoding="utf-8")
    language = detect_language(path)
    assert language is not None
    return find_code_parts(path, language, text.split("\n"))


def describe_named_parts(parts: list[Part]) -> list[str]:
    # One "first line-last line name" string per part, with the line numbers an editor shows.
    return [f"{part.start_row + 1}-{part.end_row} {part.name}" for part in parts if part.name]


@pytest.mark.parametrize(
    ("path", "named_parts"),
    [
        ("orders.py", ["9-12 read_price", "15-26 Order", "21-22 total", "24-26 is_empty"]),
        (
            "cart.js",
            [
                "5-11 addProduct",
                "13-15 countProducts",
                "17-19 clearCart",
                "25-34 Cart",
                "26-28 constructor",
                "30-33 isDeliveredFree",
            ],
        ),
        ("ProductPage.tsx", ["3-6 ProductPageProps", "8-8 Price", "10-19 ProductPage"]),
        ("RoomController.ts", ["3-15 RoomController", "7-10 findOne", "12-14 listFree"]),
        (
            "BookingService.java",
            ["5-24 BookingService", "11-13 BookingService", "15-21 book", "23-23 Status"],
        ),
    ],
)
def test_functions_and_classes_are_found_with_the_comments_above_them(
    path: str, named_parts: list[str]
) -> None:
    assert describe_named_parts(find_parts_of_fixture(path)) == named_parts


def test_every_statement_of_a_file_is_a_part() -> None:
    first_lines = {part.start_row + 1 for part in find_parts_of_fixture("cart.js")}

    # The constants, the functions, the route and the class, and then the members of the class.
    assert first_lines == {1, 3, 5, 13, 17, 21, 25, 26, 30}


@pytest.mark.parametrize("first_line", ["abstract class Room {", "interface Room {"])
def test_members_of_abstract_classes_and_interfaces_are_parts(first_line: str) -> None:
    lines = [first_line, "  id: string;", "  // In square metres.", "  size: number;", "}"]

    parts = find_code_parts("room.ts", "TypeScript", lines)

    assert [part.start_row for part in parts if part.name is None] == [1, 2, 2]


def test_functions_are_found_next_to_code_that_cannot_be_parsed() -> None:
    lines = ["def login(user:", "    return user", "", "def logout(user):", "    pass"]

    assert describe_named_parts(find_code_parts("auth.py", "Python", lines)) == ["4-5 logout"]


def test_code_in_a_language_without_a_grammar_has_no_parts() -> None:
    assert find_code_parts("main.go", "Go", ["package main", "", "func main() {", "}"]) == []


def test_heading_holds_the_text_and_the_subheadings_below_it() -> None:
    text = """# Booking service

Books rooms.

## Install

Copy the settings.

###### Database

Create the tables.

## Use
"""

    assert describe_named_parts(find_headings(text.split("\n"))) == [
        "1-14 Booking service",
        "5-12 Install",
        "9-12 Database",
        "13-14 Use",
    ]


@pytest.mark.parametrize(
    ("opening", "closing"), [("```bash", "```"), ("~~~", "~~~~"), ("   ```", "   ```")]
)
def test_comment_in_a_code_block_is_not_a_heading(opening: str, closing: str) -> None:
    lines = ["# Install", opening, "# install the packages", closing, "## Start"]

    assert describe_named_parts(find_headings(lines)) == ["1-5 Install", "5-5 Start"]


def test_code_block_ends_only_at_a_fence_as_long_as_its_first() -> None:
    lines = ["````markdown", "```", "# An example", "```", "````", "# Use"]

    assert describe_named_parts(find_headings(lines)) == ["6-6 Use"]


def test_code_between_fences_on_one_line_opens_no_block() -> None:
    assert describe_named_parts(find_headings(["```uv sync```", "# Use"])) == ["2-2 Use"]


def test_notebook_gives_its_cells_without_outputs() -> None:
    notebook = {
        "cells": [
            {"cell_type": "markdown", "source": ["# Crops\n", "\n", "The file has 22 crops."]},
            {
                "cell_type": "code",
                "source": ["# Read the file\n", "crops = read_crops()"],
                "outputs": [{"output_type": "stream", "text": ["2200 fields\n"]}],
            },
            {"cell_type": "markdown", "source": "## Rainfall"},
            {"cell_type": "code", "source": ["crops.rainfall.mean()"], "outputs": []},
        ],
        "nbformat": 4,
    }

    lines, parts = read_notebook(json.dumps(notebook))

    assert lines == [
        "# Crops",
        "",
        "The file has 22 crops.",
        "# Read the file",
        "crops = read_crops()",
        "## Rainfall",
        "crops.rainfall.mean()",
    ]
    assert {part.start_row for part in parts} == {0, 3, 5, 6}
    # The comment in the code cell is no heading, and a heading holds the cells below it.
    assert describe_named_parts(parts) == ["1-7 Crops", "6-7 Rainfall"]
