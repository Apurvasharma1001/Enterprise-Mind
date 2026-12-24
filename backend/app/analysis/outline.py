"""Find the parts of a file, such as functions, classes and headings, and their rows (D-54)."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from pydantic import BaseModel
from tree_sitter import Language, Node, Parser

GRAMMAR_OF_LANGUAGE = {
    "Python": Language(tree_sitter_python.language()),
    "JavaScript": Language(tree_sitter_javascript.language()),
    "TypeScript": Language(tree_sitter_typescript.language_typescript()),
    "Java": Language(tree_sitter_java.language()),
}
# In a .tsx file "<User>" starts an element of the page; in a .ts file it converts a type.
TSX_GRAMMAR = Language(tree_sitter_typescript.language_tsx())
# What the grammars call classes and interfaces, whose members are parts of their own.
CLASS_TYPES = frozenset(
    {
        "class_definition",
        "class_declaration",
        "abstract_class_declaration",
        "interface_declaration",
    }
)
# How a comment or a decorator above a statement starts, or a further line of a block comment.
COMMENT_STARTS = ("#", "//", "/*", "*", "@")
HEADING = re.compile(r"(#{1,6})\s+(.*\S)")
# The lines around a code block in Markdown. "```code```" on one line does not open a block.
FENCE = re.compile(r"\s*(`{3,}(?=[^`]*$)|~{3,})")


@dataclass(frozen=True)
class Part:
    """A statement, a class member, a notebook cell, or a heading with the text below it."""

    # Rows count from 0, as in tree-sitter and in a list of lines.
    start_row: int
    # The row after the last one.
    end_row: int
    # Only functions, classes and headings have one.
    name: str | None


class NotebookCell(BaseModel):
    cell_type: str
    source: str | list[str]


class Notebook(BaseModel):
    cells: list[NotebookCell]


def find_code_parts(path: str, language: str, lines: list[str]) -> list[Part]:
    """Find the statements, functions and classes of a file in a language with a grammar."""
    grammar = TSX_GRAMMAR if path.lower().endswith(".tsx") else GRAMMAR_OF_LANGUAGE.get(language)
    if grammar is None:
        return []
    tree = Parser(grammar).parse("\n".join(lines).encode())
    return list_statements(tree.root_node, lines)


def list_statements(parent: Node, lines: list[str]) -> list[Part]:
    """List the statements of a file or the members of a class, each class before its members."""
    parts = []
    for statement in parent.named_children:
        start_row = statement.start_point.row
        # The comments directly above a statement explain it, so they stay with it.
        while start_row > 0 and lines[start_row - 1].lstrip().startswith(COMMENT_STARTS):
            start_row -= 1
        definition = find_definition(statement)
        parts.append(Part(start_row, statement.end_point.row + 1, read_name(definition)))
        body = definition.child_by_field_name("body")
        if definition.type in CLASS_TYPES and body is not None:
            parts += list_statements(body, lines)
    return parts


def find_definition(statement: Node) -> Node:
    """Return what a decorated statement, an export or a constant defines, or the statement."""
    for field in ("definition", "declaration"):
        statement = statement.child_by_field_name(field) or statement
    if statement.type in {"lexical_declaration", "variable_declaration"}:
        return statement.named_children[0]
    return statement


def read_name(definition: Node) -> str | None:
    """Return the name of a function or class, or None for any other statement."""
    name = definition.child_by_field_name("name")
    # "const login = () => { ... }" has the name, and the function that is its value has the body.
    body_holder = definition.child_by_field_name("value") or definition
    if name is None or name.text is None or body_holder.child_by_field_name("body") is None:
        return None
    return name.text.decode()


def find_headings(lines: list[str]) -> list[Part]:
    """Find the headings of a Markdown text, each with the text and the subheadings below it."""
    # In a code block "# start the server" is a comment.
    headings = [
        (row, len(heading[1]), heading[2])
        for row, line in skip_code_blocks(lines)
        if (heading := HEADING.match(line))
    ]
    parts = []
    for number, (row, level, name) in enumerate(headings, start=1):
        end_rows = (end for end, next_level, _ in headings[number:] if next_level <= level)
        parts.append(Part(row, next(end_rows, len(lines)), name))
    return parts


def skip_code_blocks(lines: list[str]) -> Iterator[tuple[int, str]]:
    """Yield the lines of a Markdown text that are not in a code block, each with its row."""
    open_fence = None
    for row, line in enumerate(lines):
        if fence := FENCE.match(line):
            if open_fence is None:
                open_fence = fence[1]
            elif fence[1].startswith(open_fence):
                open_fence = None
        elif open_fence is None:
            yield row, line


def read_notebook(text: str) -> tuple[list[str], list[Part]]:
    """Return the lines of a notebook's cells without their outputs, and its cells and headings."""
    lines: list[str] = []
    text_cell_lines: list[str] = []
    cells = []
    for cell in Notebook.model_validate_json(text).cells:
        cell_lines = "".join(cell.source).split("\n")
        cells.append(Part(len(lines), len(lines) + len(cell_lines), None))
        lines += cell_lines
        # A comment in a code cell looks like a heading, so headings are looked for without those.
        is_text_cell = cell.cell_type == "markdown"
        text_cell_lines += cell_lines if is_text_cell else [""] * len(cell_lines)
    return lines, cells + find_headings(text_cell_lines)
