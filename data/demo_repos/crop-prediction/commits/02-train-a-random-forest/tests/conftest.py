import pandas as pd
import pytest

from crop_prediction.dataset import CROP, FEATURES

# One made-up field per crop, in the order of FEATURES, and far apart from the others.
TYPICAL_FIELDS = {
    "rice": [80, 45, 40, 24, 82, 6.4, 230],
    "chickpea": [40, 68, 80, 19, 17, 7.3, 80],
    "coffee": [100, 29, 30, 25, 59, 6.8, 158],
}


@pytest.fixture
def crops() -> pd.DataFrame:
    """Ten slightly different fields of each crop."""
    rows = [
        [*(value + step / 10 for value in field), crop]
        for crop, field in TYPICAL_FIELDS.items()
        for step in range(10)
    ]
    return pd.DataFrame(rows, columns=[*FEATURES, CROP])
