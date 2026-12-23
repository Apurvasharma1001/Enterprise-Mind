"""Train the network on the photos of all participants: python -m smart_attendance.train"""

import tensorflow as tf

from smart_attendance.faces import FACE_SIZE
from smart_attendance.network import build_network, save_network
from smart_attendance.personal_data import PHOTOS_FOLDER

EPOCHS = 80


def main() -> None:
    # Keras starts from random weights, so only a fixed seed gives the same network again.
    tf.keras.utils.set_random_seed(0)
    training_photos, test_photos = tf.keras.utils.image_dataset_from_directory(
        PHOTOS_FOLDER,
        color_mode="grayscale",
        image_size=(FACE_SIZE, FACE_SIZE),
        validation_split=0.2,
        subset="both",
        seed=0,
    )
    # Keras takes the names from the folders of the photos.
    names = training_photos.class_names
    network = build_network(len(names))
    network.fit(training_photos, validation_data=test_photos, epochs=EPOCHS, verbose=2)
    save_network(network, names)
    print(f"Saved a network for {len(names)} participants")


if __name__ == "__main__":
    main()
