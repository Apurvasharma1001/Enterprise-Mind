"""Build the git history of a demo repository story, and push it (D-47)."""

import shutil
from dataclasses import dataclass
from pathlib import Path

from app.github.cloner import GitCommandFailed, read_head_sha, run_git
from scripts.demo_story import MAIN_BRANCH, RepositoryStory, StoryCommit

# git runs this helper when a push needs a password. It answers with the token from git's
# environment, so the token never appears in a command line, a remote address or a git setting,
# where other programs on the machine could read it.
TOKEN_CREDENTIAL_HELPER = (
    '!f() { if test "$1" = get; then echo username=x-access-token;'
    ' echo "password=$DEMO_GITHUB_TOKEN"; fi; }; f'
)


@dataclass(frozen=True)
class BuiltHistory:
    path: Path
    # The merge commit of each merged branch, by branch name.
    merge_shas: dict[str, str]


async def build_history(story: RepositoryStory, repository_path: Path) -> BuiltHistory:
    """Make a new repository with one commit per story commit, by the story's authors and dates."""
    await run_git("init", "--quiet", "--initial-branch", MAIN_BRANCH, str(repository_path))
    made_branches: set[str] = set()
    merge_shas: dict[str, str] = {}
    for commit in story.commits:
        try:
            await switch_branch(repository_path, commit.branch, made_branches)
            await make_commit(repository_path, commit)
            if commit.tag is not None:
                await run_git("tag", commit.tag, cwd=repository_path)
        except GitCommandFailed as error:
            raise GitCommandFailed(f"{commit.folder.name}: {error}") from error
        made_branches.add(commit.branch)
        if commit.merged_branch is not None:
            merge_shas[commit.merged_branch] = await read_head_sha(repository_path)
    return BuiltHistory(repository_path, merge_shas)


async def switch_branch(repository_path: Path, branch: str, made_branches: set[str]) -> None:
    if not made_branches:
        # The first commit creates main, and the story rules put it on main.
        return
    if branch in made_branches:
        await run_git("switch", "--quiet", branch, cwd=repository_path)
    else:
        await run_git("switch", "--quiet", "--create", branch, MAIN_BRANCH, cwd=repository_path)


async def make_commit(repository_path: Path, commit: StoryCommit) -> None:
    identity = describe_identity(commit)
    if commit.merged_branch is not None:
        await run_git(
            "merge",
            "--no-ff",
            "--no-edit",
            "--quiet",
            "--message",
            commit.message,
            commit.merged_branch,
            cwd=repository_path,
            environment=identity,
        )
        return
    for path in commit.changed:
        target = repository_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(commit.folder / path, target)
    if commit.deleted:
        await run_git("rm", "--quiet", "--", *commit.deleted, cwd=repository_path)
    if commit.changed:
        # Paths by name, not --all: git add --all skips an ignored file without an error, while a
        # named one makes git fail, so a story's own .gitignore cannot quietly drop its files.
        await run_git("add", "--", *commit.changed, cwd=repository_path)
    await run_git(
        "commit", "--quiet", "--message", commit.message, cwd=repository_path, environment=identity
    )


def describe_identity(commit: StoryCommit) -> dict[str, str]:
    # git takes the author and committer of a new commit from these variables, so the history
    # shows the story's people and dates instead of this machine's user and clock.
    date = commit.date.isoformat()
    return {
        "GIT_AUTHOR_NAME": commit.author_name,
        "GIT_AUTHOR_EMAIL": commit.author_email,
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_NAME": commit.author_name,
        "GIT_COMMITTER_EMAIL": commit.author_email,
        "GIT_COMMITTER_DATE": date,
    }


async def push(repository_path: Path, remote_url: str, refspecs: list[str], token: str) -> None:
    """Push refs to remote_url, signing in with token when the remote asks for a password."""
    await run_git(
        "-c",
        f"credential.helper={TOKEN_CREDENTIAL_HELPER}",
        "push",
        "--quiet",
        remote_url,
        *refspecs,
        cwd=repository_path,
        environment={"DEMO_GITHUB_TOKEN": token},
    )
