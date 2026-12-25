from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.retrieval.evidence import Evidence
from app.retrieval.project_graph import Connection, GraphNode, SharedItem, SharedUse
from scripts.show_project_graph import describe_connections, describe_shared_items

TEAM = GraphNode("Team", 2, "Payments")
PROJECT = GraphNode("Project", 5, "Payment Service")
REPOSITORY = GraphNode("Repository", 5, "technova/payment-service")
FASTAPI = GraphNode("Technology", 1, "FastAPI")
PYTHON = GraphNode("Technology", 2, "Python")


def test_everything_a_repository_uses_stands_on_one_line() -> None:
    connections = [
        Connection(PROJECT, "HAS_REPOSITORY", REPOSITORY),
        Connection(TEAM, "OWNS", PROJECT),
        Connection(REPOSITORY, "USES", FASTAPI),
        Connection(REPOSITORY, "USES", PYTHON),
    ]

    assert describe_connections(connections) == [
        "Connections: 4",
        "  Payment Service HAS_REPOSITORY technova/payment-service",
        "  Payments OWNS Payment Service",
        "  technova/payment-service USES FastAPI, Python",
    ]


def test_shared_item_shows_one_file_of_each_project() -> None:
    service, gateway = "technova/payment-service", "technova/gateway"
    items = [
        SharedItem(
            "sales.csv",
            DatasetKind.LOCAL_FILE,
            [
                SharedUse("Payment Service", "Payments", None, Evidence(service, "4f2", "a.py", 3)),
                SharedUse("Payment Service", "Payments", None, Evidence(service, "4f2", "b.py", 9)),
                SharedUse("Gateway", "Platform", None, Evidence(gateway, "9c1", "load.py", 7)),
                SharedUse("Gateway", "Analytics", None, Evidence(gateway, "9c1", "load.py", 7)),
            ],
        ),
        SharedItem(
            "FastAPI",
            TechnologyCategory.FRAMEWORK,
            [SharedUse("Payment Service", "Payments", ">=0.115", Evidence(service, "4f2", "p"))],
        ),
    ]

    gateway_line = f"load.py line 7, https://github.com/{gateway}/blob/9c1/load.py?plain=1#L7"
    assert describe_shared_items(items) == [
        "Shared with other projects: 2",
        "  sales.csv (local file)",
        "    Payment Service, team Payments:"
        f" a.py line 3, https://github.com/{service}/blob/4f2/a.py?plain=1#L3",
        f"    Gateway, team Platform: {gateway_line}",
        f"    Gateway, team Analytics: {gateway_line}",
        "  FastAPI (framework)",
        f"    Payment Service, team Payments >=0.115: p, https://github.com/{service}/blob/4f2/p",
    ]
