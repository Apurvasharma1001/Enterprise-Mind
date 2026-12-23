"""The network that recommends crops, and the files it is saved in."""

from pathlib import Path

import pandas as pd
import tensorflow as tf

from ml_pipeline.crops import FEATURES, read_measurements

NETWORK_FILE = Path("models/crop_network.keras")
# The network answers with a probability per crop, in the order of this list.
CROP_NAMES_FILE = Path("models/crops.txt")


def build_network(fields: pd.DataFrame, crop_count: int) -> tf.keras.Model:
    """Make an untrained network, whose first layer scales measurements like the given fields."""
    scaling = tf.keras.layers.Normalization()
    scaling.adapt(read_measurements(fields))
    network = tf.keras.Sequential(
        [
            tf.keras.Input(shape=(len(FEATURES),)),
            scaling,
            tf.keras.layers.Dense(32, activation="relu"),
            tf.keras.layers.Dense(32, activation="relu"),
            tf.keras.layers.Dense(crop_count, activation="softmax"),
        ]
    )
    network.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return network


def save_network(network: tf.keras.Model, crop_names: list[str]) -> None:
    """Save the network and the crops that its outputs stand for."""
    NETWORK_FILE.parent.mkdir(exist_ok=True)
    network.save(NETWORK_FILE)
    CROP_NAMES_FILE.write_text("\n".join(crop_names) + "\n", encoding="utf-8")
