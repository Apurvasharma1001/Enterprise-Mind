from smart_attendance.sightings import Sightings

ASHA = ("Asha Menon", 0.98)
DEV = ("Dev Khanna", 0.95)


def test_a_participant_is_signed_in_at_the_fifth_picture_in_a_row():
    sightings = Sightings()

    signed_in = [sightings.add_picture([ASHA]) for _ in range(6)]

    assert signed_in == [[], [], [], [], ["Asha Menon"], []]


def test_one_picture_of_somebody_else_starts_the_count_again():
    sightings = Sightings()

    for answer in [ASHA] * 4 + [DEV] + [ASHA] * 4:
        assert sightings.add_picture([answer]) == []


def test_two_participants_are_counted_side_by_side():
    sightings = Sightings()
    for _ in range(4):
        sightings.add_picture([ASHA, DEV])

    assert set(sightings.add_picture([ASHA, DEV])) == {"Asha Menon", "Dev Khanna"}


def test_answers_with_a_low_probability_do_not_count():
    sightings = Sightings()

    for _ in range(10):
        assert sightings.add_picture([("Asha Menon", 0.6)]) == []
