import pytest
from fastapi.routing import APIRoute

from app.api import hierarchy, projects, repositories, users
from app.api.dependencies import get_edit_session

ROUTERS = (hierarchy.router, projects.router, repositories.router, users.router)
EDIT_ROUTES = [
    route
    for router in ROUTERS
    for route in router.routes
    if isinstance(route, APIRoute) and route.methods != {"GET"}
]


@pytest.mark.parametrize("route", EDIT_ROUTES, ids=lambda route: route.name)
def test_every_route_that_edits_something_updates_the_knowledge_graph(route: APIRoute) -> None:
    assert get_edit_session in {dependency.call for dependency in route.dependant.dependencies}
