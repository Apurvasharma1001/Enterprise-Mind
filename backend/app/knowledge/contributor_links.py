"""Link contributors to the users they are, by commit email and then by GitHub login (FR-15).

The function writes links and returns nothing to a user, so it takes no access scope. The
analysis-worker runs it after storing a repository's contributors, and the profile and user
edits run it after a commit email or a GitHub username changes (D-43).
"""

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RepositoryContributor, User, UserCommitIdentity


async def link_contributors(session: AsyncSession) -> None:
    """Point every contributor at the user whose profile names its address or GitHub login."""
    # A commit email registered on a profile decides first (D-38); otherwise the login in a GitHub
    # noreply address is compared with the users' GitHub usernames (D-37). Both are in lower
    # case: usernames by a CHECK rule, logins because they come from lower-case addresses.
    user_of_email = (
        select(UserCommitIdentity.user_id)
        .where(UserCommitIdentity.email == RepositoryContributor.git_email)
        .scalar_subquery()
    )
    user_of_login = (
        select(User.id)
        .where(User.github_username == RepositoryContributor.github_login)
        .scalar_subquery()
    )
    linked_user_id = func.coalesce(user_of_email, user_of_login)
    # Every contributor is checked, so a profile change reaches all repositories, but only the
    # links that change are written.
    await session.execute(
        update(RepositoryContributor)
        .where(RepositoryContributor.user_id.is_distinct_from(linked_user_id))
        .values(user_id=linked_user_id)
    )
