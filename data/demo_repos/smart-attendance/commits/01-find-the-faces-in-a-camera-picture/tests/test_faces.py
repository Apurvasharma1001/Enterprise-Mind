from smart_attendance.faces import FACE_SIZE, cut_out_faces


def test_each_face_becomes_a_small_gray_square(two_faces):
    faces = cut_out_faces(two_faces)

    assert [face.shape for face in faces] == [(FACE_SIZE, FACE_SIZE), (FACE_SIZE, FACE_SIZE)]


def test_an_empty_picture_has_no_faces(empty_picture):
    assert cut_out_faces(empty_picture) == []


def test_a_face_far_away_is_left_out(distant_face):
    assert cut_out_faces(distant_face) == []
