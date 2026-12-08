"""Small git repositories in a temporary folder, for tests that run real git commands."""

from pathlib import Path

from app.github.cloner import run_git


async def create_repository(repository_path: Path) -> Path:
    await run_git("init", "--initial-branch=main", str(repository_path))
    await run_git("config", "user.name", "Test Author", cwd=repository_path)
    await run_git("config", "user.email", "author@example.com", cwd=repository_path)
    # A filtered clone needs the server to allow filters; GitHub does.
    await run_git("config", "uploadpack.allowFilter", "true", cwd=repository_path)
    return repository_path


async def commit_all(repository_path: Path, message: str, *commit_options: str) -> None:
    await run_git("add", "--all", cwd=repository_path)
    await run_git("commit", "--message", message, *commit_options, cwd=repository_path)


def write_file(file_path: Path, text: str) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(text)


def clone_url(repository_path: Path) -> str:
    # A file:// address makes git talk to the source as to a server; a plain path would copy it.
    return repository_path.as_uri()


async def list_missing_objects(clone_path: Path) -> list[str]:
    # --missing=print marks with "?" each object the history needs that is not on disk.
    objects = await run_git("rev-list", "--objects", "--all", "--missing=print", cwd=clone_path)
    return [line for line in objects.splitlines() if line.startswith("?")]
