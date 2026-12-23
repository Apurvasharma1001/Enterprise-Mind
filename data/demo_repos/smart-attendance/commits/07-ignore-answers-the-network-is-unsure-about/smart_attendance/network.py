"""The network that recognizes the participants."""

import numpy as np
import tensorflow as tf

from smart_attendance.faces import FACE_SIZE
from smart_attendance.personal_data import NAMES_FILE, NETWORK_FILE


def build_network(participant_count: int) -> tf.keras.Model:
    """Make an untrained network that gives a probability for each participant."""
    layers = tf.keras.layers
    network = tf.keras.Sequential(
        [
            tf.keras.Input(shape=(FACE_SIZE, FACE_SIZE, 1)),
            # The random layers change the photos a little in every round of the training, so that
            # the network does not learn the light and the exact place of the face.
            layers.RandomTranslation(0.1, 0.1),
            layers.RandomZoom(0.1),
            layers.RandomContrast(0.3),
            layers.Rescaling(1 / 255),
            layers.Conv2D(16, 3, strides=2, activation="relu"),
            # As in MobileNet, a depthwise layer and a layer of size 1 do the work of one full
            # layer with far fewer weights.
            layers.DepthwiseConv2D(3, strides=2, activation="relu"),
            layers.Conv2D(32, 1, activation="relu"),
            layers.DepthwiseConv2D(3, strides=2, activation="relu"),
            layers.Conv2D(32, 1, activation="relu"),
            layers.Flatten(),
            layers.Dropout(0.3),
            layers.Dense(participant_count, activation="softmax"),
        ]
    )
    network.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return network


def save_network(network: tf.keras.Model, names: list[str]) -> None:
    """Save the network and the participants that its outputs stand for."""
    NETWORK_FILE.parent.mkdir(exist_ok=True)
    network.save(NETWORK_FILE)
    NAMES_FILE.write_text("\n".join(names) + "\n", encoding="utf-8")


def load_network() -> tuple[tf.keras.Model, list[str]]:
    """Load the saved network and the participants that its outputs stand for."""
    names = NAMES_FILE.read_text(encoding="utf-8").splitlines()
    return tf.keras.models.load_model(NETWORK_FILE), names


def recognize_face(
    network: tf.keras.Model, names: list[str], face: np.ndarray
) -> tuple[str, float]:
    """Give the participant with the highest probability, and that probability."""
    # The network takes a list of pictures, here with one gray picture in it. For a single one,
    # calling the network is faster than predict().
    [probabilities] = network(face[np.newaxis, :, :, np.newaxis], training=False).numpy()
    return names[probabilities.argmax()], float(probabilities.max())
