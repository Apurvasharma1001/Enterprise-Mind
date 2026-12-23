"""The usual rainfall at the trial farms, for fields near one of them."""

import pandas as pd


def load_farm_rainfall() -> pd.DataFrame:
    """Read the rainfall in millimeters, with a row for each farm and a column for each month."""
    return pd.read_csv("data/farm_rainfall.csv", index_col="farm")
