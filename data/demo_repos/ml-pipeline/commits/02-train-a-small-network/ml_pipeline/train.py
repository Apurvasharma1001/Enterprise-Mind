"""Train the network on the training fields: python -m ml_pipeline.train"""

import pandas as pd
import tensorflow as tf

from ml_pipeline.crops import CROP, read_measurements
from ml_pipeline.network import build_network, save_network
from ml_pipeline.prepare import TRAINING_FILE

EPOCHS = 60
VALIDATION_SHARE = 0.2


def train_network(fields: pd.DataFrame, crop_names: list[str]) -> tf.keras.Model:
    """Fit a new network to the fields, with an output for each crop name."""
    network = build_network(fields, len(crop_names))
    # The network learns a crop as its position in the list of crop names.
    crop_positions = fields[CROP].map(crop_names.index).to_numpy()
    network.fit(
        read_measurements(fields),
        crop_positions,
        epochs=EPOCHS,
        validation_split=VALIDATION_SHARE,
        verbose=2,
    )
    return network


def main() -> None:
    # Keras starts from random weights, so only a fixed seed gives the same network again.
    tf.keras.utils.set_random_seed(0)
    fields = pd.read_csv(TRAINING_FILE)
    crop_names = sorted(fields[CROP].unique())
    save_network(train_network(fields, crop_names), crop_names)
    print(f"Saved a network for {len(crop_names)} crops")


if __name__ == "__main__":
    main()
