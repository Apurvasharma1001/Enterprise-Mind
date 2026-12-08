import logging
from pathlib import Path

import pytest

from app.analysis.manifests.dependency import Dependency, Ecosystem
from app.analysis.manifests.reader import read_manifests
from tests.git_repositories import write_file


def test_manifests_are_found_by_file_name_in_any_folder(tmp_path: Path) -> None:
    write_file(tmp_path / "backend" / "requirements-dev.txt", "pytest>=8.3\n")
    write_file(tmp_path / "deploy" / "Dockerfile.prod", "FROM python:3.12-slim\n")
    write_file(tmp_path / "web" / "package.json", '{"dependencies": {"react": "^18.3.1"}}\n')
    write_file(tmp_path / "README.md", "requests==2.32.3\n")
    paths = [
        "README.md",
        "backend/requirements-dev.txt",
        "deploy/Dockerfile.prod",
        "web/package.json",
    ]

    assert read_manifests(tmp_path, paths) == [
        Dependency("pytest", ">=8.3", Ecosystem.PYPI, "backend/requirements-dev.txt"),
        Dependency("python", "3.12-slim", Ecosystem.DOCKER, "deploy/Dockerfile.prod"),
        Dependency("react", "^18.3.1", Ecosystem.NPM, "web/package.json"),
    ]


def test_manifest_with_a_byte_order_mark_is_read(tmp_path: Path) -> None:
    write_file(tmp_path / "package.json", '﻿{"dependencies": {"vue": "^3.5.13"}}\n')

    assert read_manifests(tmp_path, ["package.json"]) == [
        Dependency("vue", "^3.5.13", Ecosystem.NPM, "package.json"),
    ]


def test_broken_manifests_are_skipped_with_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write_file(tmp_path / "Cargo.toml", "[dependencies\n")
    write_file(tmp_path / "package.json", "[" * 100_000)
    write_file(tmp_path / "requirements.txt", "fastapi>=0.115\n")

    with caplog.at_level(logging.WARNING):
        dependencies = read_manifests(tmp_path, ["Cargo.toml", "package.json", "requirements.txt"])

    assert dependencies == [Dependency("fastapi", ">=0.115", Ecosystem.PYPI, "requirements.txt")]
    assert "skipped manifest Cargo.toml" in caplog.text
    assert "skipped manifest package.json" in caplog.text
