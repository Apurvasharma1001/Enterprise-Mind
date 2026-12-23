"""Drawn faces, so that the tests need no photo of a real person."""

import cv2
import numpy as np
import pytest


def draw_face(picture: np.ndarray, center: tuple[int, int], height: int) -> np.ndarray:
    """Draw a light oval with two eyes and a mouth, which is enough for the detector."""
    x, y = center
    light, dark = (200, 200, 200), (50, 50, 50)
    cv2.ellipse(picture, center, (height * 38 // 100, height // 2), 0, 0, 360, light, -1)
    for side in (-1, 1):
        eye = (x + side * height * 16 // 100, y - height // 10)
        cv2.ellipse(picture, eye, (height // 10, height * 6 // 100), 0, 0, 360, dark, -1)
    mouth = (x, y + height // 4)
    cv2.ellipse(picture, mouth, (height * 14 // 100, height * 4 // 100), 0, 0, 360, dark, -1)
    return picture


@pytest.fixture
def empty_picture() -> np.ndarray:
    return np.full((480, 640, 3), 60, np.uint8)


@pytest.fixture
def one_face(empty_picture) -> np.ndarray:
    return draw_face(empty_picture.copy(), (320, 240), 220)


@pytest.fixture
def two_faces(empty_picture) -> np.ndarray:
    return draw_face(draw_face(empty_picture.copy(), (170, 240), 220), (470, 240), 220)


@pytest.fixture
def distant_face(empty_picture) -> np.ndarray:
    return draw_face(empty_picture.copy(), (320, 240), 60)
