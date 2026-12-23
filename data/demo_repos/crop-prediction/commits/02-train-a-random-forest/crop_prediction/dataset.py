"""The crop recommendation data: one row per field, with its measurements and its crop."""

import pandas as pd

# The columns as Kaggle's file names them. N, P and K are the nitrogen, phosphorus and potassium
# in the soil; the temperature is in degrees Celsius, the humidity in percent and the rainfall in
# millimeters.
FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
CROP = "label"


def load_crops() -> pd.DataFrame:
    """Read the file that scripts/download_data.sh saves, from the root of the repository."""
    return pd.read_csv("data/Crop_recommendation.csv")
