"""How often the network is right."""

import pandas as pd


def measure_each_crop(actual: pd.Series, predicted: pd.Series) -> pd.Series:
    """Give the share of right answers for each crop, the worst first."""
    return (predicted == actual).groupby(actual).mean().sort_values()
