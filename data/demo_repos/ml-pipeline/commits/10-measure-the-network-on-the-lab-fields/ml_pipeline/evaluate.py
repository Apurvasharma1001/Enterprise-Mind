"""Measure the network on fields it has not seen: python -m ml_pipeline.evaluate"""

import pandas as pd
import tensorflow as tf

from ml_pipeline.crops import CROP
from ml_pipeline.network import load_network, predict_crops
from ml_pipeline.prepare import TEST_FILE
from ml_pipeline.scores import measure_each_crop


def report_scores(
    network: tf.keras.Model, crop_names: list[str], fields: pd.DataFrame, description: str
) -> None:
    """Print the share of right answers for all of the fields and for each crop."""
    predicted = predict_crops(network, crop_names, fields)
    print(f"Right for {(predicted == fields[CROP]).mean():.1%} of the {description}")
    for crop, share in measure_each_crop(fields[CROP], predicted).items():
        print(f"  {crop}: {share:.0%}")


def main() -> None:
    network, crop_names = load_network()
    report_scores(network, crop_names, pd.read_csv(TEST_FILE), "test fields")
    # "dvc pull" fetches the lab's results, which have the columns of Kaggle's file.
    lab_fields = pd.read_csv("data/soil_lab_results.csv")
    report_scores(network, crop_names, lab_fields, "soil lab's fields")


if __name__ == "__main__":
    main()
