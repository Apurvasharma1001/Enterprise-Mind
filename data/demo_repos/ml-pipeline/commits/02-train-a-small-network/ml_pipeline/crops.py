"""The crop data from Kaggle: one row per field, with its measurements and its crop."""

import kagglehub
import numpy as np
import pandas as pd

# The columns as Kaggle's file names them. N, P and K are the nitrogen, phosphorus and potassium
# in the soil.
FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
CROP = "label"


def download_crops() -> pd.DataFrame:
    """Read the crop data, which kagglehub downloads once and then keeps in its cache."""
    crops_file = kagglehub.dataset_download(
        "atharvaingle/crop-recommendation-dataset", path="Crop_recommendation.csv"
    )
    return pd.read_csv(crops_file)


def read_measurements(fields: pd.DataFrame) -> np.ndarray:
    """Give the measurements of the fields in the order and number type of the network."""
    return fields[FEATURES].to_numpy("float32")
