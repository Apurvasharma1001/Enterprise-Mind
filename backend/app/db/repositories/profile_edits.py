"""The signed-in user's own profile: their GitHub username and their commit emails (FR-08)."""

from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import AccessScope, require_scope
from app.db.models import User, UserCommitIdentity
from app.db.repositories.hierarchy_edits import EditConflict, save
from app.knowledge.contributor_links import link_contributors


async def list_commit_emails(session: AsyncSession, scope: AccessScope) -> list[str]:
    """The addresses the signed-in user writes commits with, in alphabetical order."""
    require_scope(scope)
    emails = await session.scalars(
        select(UserCommitIdentity.email)
        .where(UserCommitIdentity.user_id == scope.user_id)
        .order_by(UserCommitIdentity.email)
    )
    return list(emails)


async def update_profile(
    session: AsyncSession, scope: AccessScope, changes: Mapping[str, Any]
) -> None:
    """Change the signed-in user's GitHub username or replace their commit emails."""
    require_scope(scope)
    if "commit_emails" in changes:
        await replace_commit_emails(session, scope, changes["commit_emails"])
    if "github_username" in changes:
        user = await session.get_one(User, scope.user_id)
        user.github_username = changes["github_username"]
    await save(session)
    # Both decide which contributors are this user's, in every repository already analysed.
    await link_contributors(session)


async def replace_commit_emails(
    session: AsyncSession, scope: AccessScope, commit_emails: Collection[str]
) -> None:
    emails = sorted(set(commit_emails))
    # Checked before any change so the reply can name the address. The primary key still stops
    # two users who register the same address at the same moment.
    taken_email = await find_email_of_another_user(session, scope, emails)
    if taken_email is not None:
        raise EditConflict(f"{taken_email} belongs to another user")
    stored_emails = set(await list_commit_emails(session, scope))
    await session.execute(
        delete(UserCommitIdentity).where(
            UserCommitIdentity.user_id == scope.user_id, UserCommitIdentity.email.not_in(emails)
        )
    )
    session.add_all(
        UserCommitIdentity(email=email, user_id=scope.user_id)
        for email in emails
        if email not in stored_emails
    )


async def find_email_of_another_user(
    session: AsyncSession, scope: AccessScope, emails: list[str]
) -> str | None:
    # Another user's sign-in email counts as theirs, so nobody can claim a colleague's commits.
    sign_in_email = await session.scalar(
        select(User.email)
        .where(User.email.in_(emails), User.id != scope.user_id)
        .order_by(User.email)
        .limit(1)
    )
    if sign_in_email is not None:
        return sign_in_email
    return await session.scalar(
        select(UserCommitIdentity.email)
        .where(UserCommitIdentity.email.in_(emails), UserCommitIdentity.user_id != scope.user_id)
        .order_by(UserCommitIdentity.email)
        .limit(1)
    )
