from pathlib import Path

import pytest

from app.analysis.file_inventory import (
    BINARY_CHECK_BYTES,
    MAX_FILE_SIZE_BYTES,
    is_vendored_or_generated,
    measure_text_files,
)


@pytest.mark.parametrize(
    "path",
    [
        "node_modules/react/index.js",
        "frontend/node_modules/react/index.js",
        ".venv/lib/site.py",
        "dist/bundle.js",
        "src/__pycache__/main.cpython-312.pyc",
        "static/app.min.js",
        "static/site.min.css",
    ],
)
def test_vendored_and_generated_paths_are_skipped(path: str) -> None:
    assert is_vendored_or_generated(path)


@pytest.mark.parametrize("path", ["app/main.py", "scripts/build", "docs/vendor.md"])
def test_source_files_and_files_named_like_skipped_folders_are_kept(path: str) -> None:
    assert not is_vendored_or_generated(path)


def test_files_over_one_megabyte_and_binary_files_are_left_out(tmp_path: Path) -> None:
    (tmp_path / "limit.txt").write_bytes(b"a" * MAX_FILE_SIZE_BYTES)
    (tmp_path / "too-large.txt").write_bytes(b"a" * (MAX_FILE_SIZE_BYTES + 1))
    (tmp_path / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    # Like git, the check reads only the start of a file.
    (tmp_path / "late-nul.txt").write_bytes(b"a" * BINARY_CHECK_BYTES + b"\0")
    paths = ["limit.txt", "too-large.txt", "logo.png", "late-nul.txt"]

    assert measure_text_files(tmp_path, paths) == {
        "limit.txt": MAX_FILE_SIZE_BYTES,
        "late-nul.txt": BINARY_CHECK_BYTES + 1,
    }
