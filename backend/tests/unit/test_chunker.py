import json
from pathlib import Path

import pytest

from app.analysis.chunker import (
    MAX_CHUNK_LINES,
    MAX_CHUNK_TOKENS,
    MAX_LINE_CHARACTERS,
    Chunk,
    ChunkKind,
    chunk_file,
    estimate_tokens,
)
from tests.git_repositories import write_file

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def chunk_text(folder: Path, path: str, text: str) -> list[Chunk]:
    write_file(folder / path, text)
    return chunk_file(folder, path, "technova-demo/shop")


def describe_chunks(chunks: list[Chunk]) -> list[str]:
    # One "first line-last line names" string per chunk.
    return [
        " ".join([f"{chunk.start_line}-{chunk.end_line}", *chunk.header.split("\n")[1:]])
        for chunk in chunks
    ]


def make_function(name: str, line_count: int, indent: str = "") -> str:
    # Each line below the first counts 10 tokens, so 40 of them fill a chunk.
    body = [f"{indent}    cost += price * number + {line}" for line in range(1, line_count)]
    return "\n".join([f"{indent}def {name}():", *body])


def test_short_file_is_one_chunk_that_says_where_it_comes_from(tmp_path: Path) -> None:
    text = "def add(cart):\n    cart.append(1)\n\n\ndef clear(cart):\n    cart.clear()\n"

    assert chunk_text(tmp_path, "shop/cart.py", text) == [
        Chunk(
            path="shop/cart.py",
            language="Python",
            kind=ChunkKind.CODE,
            start_line=1,
            end_line=6,
            header="technova-demo/shop shop/cart.py\nadd, clear",
            text=text.rstrip(),
        )
    ]


def test_chunk_ends_before_the_function_that_does_not_fit(tmp_path: Path) -> None:
    functions = [make_function(name, 15) for name in ("first", "second", "third")]

    chunks = chunk_text(tmp_path, "prices.py", "\n\n\n".join(functions))

    assert describe_chunks(chunks) == ["1-32 first, second", "35-49 third"]


def test_function_that_fills_a_chunk_exactly_is_not_repeated(tmp_path: Path) -> None:
    functions = [make_function("first", 40), make_function("second", 10)]

    chunks = chunk_text(tmp_path, "prices.py", "\n".join(functions))

    assert describe_chunks(chunks) == ["1-40 first", "41-50 second"]


def test_long_class_is_cut_between_its_methods(tmp_path: Path) -> None:
    methods = [make_function(name, 25, indent="    ") for name in ("add", "remove")]

    chunks = chunk_text(tmp_path, "cart.py", "class Cart:\n" + "\n\n".join(methods))

    assert describe_chunks(chunks) == ["1-26 Cart, add", "28-52 Cart, remove"]


def test_long_function_is_cut_inside_and_its_last_lines_are_repeated(tmp_path: Path) -> None:
    chunks = chunk_text(tmp_path, "prices.py", make_function("add_up", 100))

    assert describe_chunks(chunks) == ["1-40 add_up", "31-70 add_up", "61-100 add_up"]


def test_chunk_of_short_lines_ends_at_the_line_limit(tmp_path: Path) -> None:
    chunks = chunk_text(tmp_path, "settings.yml", "- item\n" * 100)

    assert describe_chunks(chunks) == ["1-60", "51-100"]


def test_few_long_lines_repeat_a_quarter_of_them_at_most(tmp_path: Path) -> None:
    # Each paragraph counts 100 tokens, so four of them fill a chunk.
    paragraphs = "\n".join(["word " * 100] * 7)

    assert describe_chunks(chunk_text(tmp_path, "guide.rst", paragraphs)) == ["1-4", "4-7"]


def test_document_is_cut_at_its_headings(tmp_path: Path) -> None:
    section = "word " * 250
    text = f"# Shop\n\n{section}\n\n## Prices\n\n{section}\n\n## Orders\n"

    chunks = chunk_text(tmp_path, "docs/guide.md", text)

    assert describe_chunks(chunks) == ["1-3 Shop", "5-9 Shop, Prices, Orders"]


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("README.md", ChunkKind.README),
        ("docs/readme.rst", ChunkKind.README),
        ("README", ChunkKind.README),
        ("docs/design.md", ChunkKind.DOC),
        ("CHANGELOG.rst", ChunkKind.DOC),
        ("readme_test.go", ChunkKind.CODE),
        ("Dockerfile", ChunkKind.CODE),
        ("deploy/settings.yml", ChunkKind.CODE),
    ],
)
def test_chunk_tells_code_readmes_and_other_documents_apart(
    tmp_path: Path, path: str, kind: ChunkKind
) -> None:
    assert [chunk.kind for chunk in chunk_text(tmp_path, path, "Some text\n")] == [kind]


@pytest.mark.parametrize("path", ["data/crops.csv", "package-lock.json", "LICENSE", "logo.svg"])
def test_data_and_files_of_no_known_language_give_no_chunks(tmp_path: Path, path: str) -> None:
    assert chunk_text(tmp_path, path, "Some text\n") == []


@pytest.mark.parametrize("text", ["", "\n\n  \n"])
def test_file_without_text_gives_no_chunks(tmp_path: Path, text: str) -> None:
    assert chunk_text(tmp_path, "shop/__init__.py", text) == []


def test_notebook_chunks_have_no_line_numbers(tmp_path: Path) -> None:
    cells = [
        {"cell_type": "markdown", "source": ["# Rainfall per crop"]},
        {"cell_type": "code", "source": ["crops.mean()"], "outputs": [{"text": ["182.5"]}]},
    ]

    chunks = chunk_text(tmp_path, "explore.ipynb", json.dumps({"cells": cells}))

    assert [(chunk.start_line, chunk.end_line, chunk.text) for chunk in chunks] == [
        (None, None, "# Rainfall per crop\ncrops.mean()")
    ]
    assert chunks[0].header == "technova-demo/shop explore.ipynb\nRainfall per crop"


@pytest.mark.parametrize("text", ["not a notebook", '{"worksheets": []}'])
def test_notebook_that_cannot_be_read_is_skipped(tmp_path: Path, text: str) -> None:
    assert chunk_text(tmp_path, "explore.ipynb", text) == []


def test_name_that_occurs_twice_is_in_the_header_once(tmp_path: Path) -> None:
    text = "class Cart {\n  Cart() {}\n  void add(int id) {}\n  void add(Sku sku) {}\n}\n"

    assert describe_chunks(chunk_text(tmp_path, "Cart.java", text)) == ["1-5 Cart, add"]


def test_header_does_not_grow_with_the_number_of_functions(tmp_path: Path) -> None:
    functions = "\n".join(f"def check_the_price_{number}(): ..." for number in range(20))

    [chunk] = chunk_text(tmp_path, "checks.py", functions)

    names = chunk.header.split("\n")[1]
    assert names.startswith("check_the_price_0, check_the_price_1, ")
    assert len(names) == 200


def test_text_that_nobody_wrote_by_hand_is_cut_off(tmp_path: Path) -> None:
    [chunk] = chunk_text(tmp_path, "bundle.js", "a" * (MAX_LINE_CHARACTERS + 1))

    assert len(chunk.text) == MAX_LINE_CHARACTERS


def test_byte_order_mark_and_stray_bytes_do_not_hide_a_text(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_bytes(b"\xef\xbb\xbf# Shop\r\n\r\nPrices in \x80 only.\r\n")

    [chunk] = chunk_file(tmp_path, "README.md", "technova-demo/shop")

    assert chunk.header == "technova-demo/shop README.md\nShop"
    assert chunk.text == "# Shop\n\nPrices in \N{REPLACEMENT CHARACTER} only."


@pytest.mark.parametrize(
    ("line", "tokens"),
    [
        ("", 0),
        ("read the file", 3),
        ("authentication", 4),
        ("check_password(user)", 8),
    ],
)
def test_tokens_are_counted_per_symbol_and_per_four_letters(line: str, tokens: int) -> None:
    assert estimate_tokens(line) == tokens


def test_chunks_of_this_project_hold_every_line_at_its_number_and_fit_the_models() -> None:
    source_files = sorted((PROJECT_ROOT / "backend" / "app").rglob("*.py"))
    for file_path in [PROJECT_ROOT / "README.md", *source_files]:
        path = file_path.relative_to(PROJECT_ROOT).as_posix()
        lines = file_path.read_text(encoding="utf-8").split("\n")
        covered: set[int] = set()
        for chunk in chunk_file(PROJECT_ROOT, path, "technova-demo/shop"):
            assert chunk.start_line is not None and chunk.end_line is not None
            chunk_lines = lines[chunk.start_line - 1 : chunk.end_line]
            assert chunk.text == "\n".join(chunk_lines), path
            assert len(chunk_lines) <= MAX_CHUNK_LINES
            tokens = sum(estimate_tokens(line) for line in chunk_lines)
            assert tokens <= MAX_CHUNK_TOKENS or len(chunk_lines) == 1
            covered |= set(range(chunk.start_line, chunk.end_line + 1))
        numbers_of_lines_with_text = {
            number for number, line in enumerate(lines, start=1) if line.strip()
        }
        assert numbers_of_lines_with_text <= covered, path
