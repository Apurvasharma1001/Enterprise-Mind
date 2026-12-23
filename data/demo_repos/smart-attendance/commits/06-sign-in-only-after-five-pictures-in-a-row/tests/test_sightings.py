from smart_attendance.sightings import Sightings


def test_a_participant_is_signed_in_at_the_fifth_picture_in_a_row():
    sightings = Sightings()

    signed_in = [sightings.add_picture({"Asha Menon"}) for _ in range(6)]

    assert signed_in == [[], [], [], [], ["Asha Menon"], []]


def test_one_picture_of_somebody_else_starts_the_count_again():
    sightings = Sightings()

    for name in ["Asha Menon"] * 4 + ["Dev Khanna"] + ["Asha Menon"] * 4:
        assert sightings.add_picture({name}) == []


def test_two_participants_are_counted_side_by_side():
    sightings = Sightings()
    for _ in range(4):
        sightings.add_picture({"Asha Menon", "Dev Khanna"})

    assert set(sightings.add_picture({"Asha Menon", "Dev Khanna"})) == {"Asha Menon", "Dev Khanna"}
