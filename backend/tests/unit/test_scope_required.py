from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.access_scope import ScopeRequired
from app.db.repositories.hierarchy import list_departments, list_teams, list_users

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("list_function", [list_departments, list_teams, list_users])
async def test_hierarchy_reads_refuse_to_run_without_a_scope(
    list_function: Callable[[AsyncSession, Any], Awaitable[object]],
) -> None:
    # The session has no database, so the read must stop before it would need one.
    with pytest.raises(ScopeRequired):
        await list_function(AsyncSession(), None)
