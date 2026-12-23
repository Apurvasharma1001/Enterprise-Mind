"""Measure the network on the test fields: python -m ml_pipeline.evaluate"""

import pandas as pd

from ml_pipeline.crops import CROP
from ml_pipeline.network import load_network, predict_crops
from ml_pipeline.prepare import TEST_FILE
from ml_pipeline.scores import measure_each_crop


def main() -> None:
    network, crop_names = load_network()
    fields = pd.read_csv(TEST_FILE)
    predicted = predict_crops(network, crop_names, fields)
    print(f"Right for {(predicted == fields[CROP]).mean():.1%} of the test fields")
    for crop, share in measure_each_crop(fields[CROP], predicted).items():
        print(f"  {crop}: {share:.0%}")


if __name__ == "__main__":
    main()
