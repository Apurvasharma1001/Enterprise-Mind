import pandas as pd
import pytest

from ml_pipeline.crops import CROP, FEATURES


@pytest.fixture
def crops() -> pd.DataFrame:
    """Twenty made-up fields of each of three crops, grouped by crop as in Kaggle's file."""
    fields = pd.DataFrame({feature: range(60) for feature in FEATURES})
    fields[CROP] = ["rice"] * 20 + ["maize"] * 20 + ["coffee"] * 20
    return fields
