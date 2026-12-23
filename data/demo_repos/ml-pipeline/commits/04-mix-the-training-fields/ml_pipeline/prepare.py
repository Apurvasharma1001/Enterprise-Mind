"""Split the crop data into training and test fields: python -m ml_pipeline.prepare"""

from pathlib import Path

import pandas as pd

from ml_pipeline.crops import CROP, download_crops

TRAINING_FILE = Path("data/training_fields.csv")
TEST_FILE = Path("data/test_fields.csv")
TEST_SHARE = 0.2


def split_fields(crops: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Set aside the same share of every crop's fields for testing, and mix the others."""
    test_fields = crops.groupby(CROP).sample(frac=TEST_SHARE, random_state=0)
    # Kaggle's file is grouped by crop, and Keras takes the last rows as validation data.
    # Without mixing, the network would never learn from the last crops.
    training_fields = crops.drop(test_fields.index).sample(frac=1, random_state=0)
    return training_fields, test_fields


def main() -> None:
    training_fields, test_fields = split_fields(download_crops())
    TRAINING_FILE.parent.mkdir(exist_ok=True)
    training_fields.to_csv(TRAINING_FILE, index=False)
    test_fields.to_csv(TEST_FILE, index=False)
    print(f"{len(training_fields)} fields to train on, {len(test_fields)} to test with")


if __name__ == "__main__":
    main()
