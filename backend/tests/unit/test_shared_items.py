import pytest

from app.agents.knowledge_graph import describe_shared_items
from app.analysis.dataset_rules import DatasetKind
from app.analysis.known_technologies import TechnologyCategory
from app.retrieval.evidence import Evidence
from app.retrieval.project_graph import SharedItem, SharedUse
from app.retrieval.project_names import FoundProject

SHOP = FoundProject(7, "Web Shop", "Payments", "Web Shop", ["technova/shop"])
USES = [
    SharedUse("Web Shop", "Payments", None, Evidence("technova/shop", "4f2", "go.mod")),
    SharedUse("Portal", "Platform", None, Evidence("technova/portal", "9c1", "go.mod")),
]
REDIS = SharedItem("Redis", TechnologyCategory.DATABASE, USES)
SALES = SharedItem("owner/sales", DatasetKind.KAGGLE, USES)


@pytest.mark.parametrize(
    ("items", "total"),
    [
        (
            [REDIS],
            "No other project in your access scope uses a dataset of Web Shop. Web Shop has"
            " 1 technology (Redis) in common with other projects in your access scope, going by"
            " their names.",
        ),
        (
            [SALES],
            "No other project in your access scope uses a technology of Web Shop. Web Shop has"
            " 1 dataset (owner/sales) in common with other projects in your access scope, going by"
            " their names.",
        ),
    ],
)
def test_total_says_when_no_dataset_or_no_technology_is_shared(
    items: list[SharedItem], total: str
) -> None:
    assert describe_shared_items(SHOP, items, "What about it?")[0].text == total
