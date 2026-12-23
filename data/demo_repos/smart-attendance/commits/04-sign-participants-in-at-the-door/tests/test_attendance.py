from datetime import date, datetime

import pytest

from smart_attendance.attendance import list_arrivals, sign_in


@pytest.fixture(autouse=True)
def start_in_an_empty_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_only_the_first_arrival_of_a_day_is_noted():
    assert sign_in("Asha Menon", datetime(2026, 4, 17, 9, 2))
    assert not sign_in("Asha Menon", datetime(2026, 4, 17, 13, 30))

    assert list_arrivals(date(2026, 4, 17)) == [("Asha Menon", "09:02")]


def test_every_day_has_its_own_arrivals():
    sign_in("Asha Menon", datetime(2026, 4, 16, 9, 10))

    assert sign_in("Asha Menon", datetime(2026, 4, 17, 9, 2))
    assert list_arrivals(date(2026, 4, 16)) == [("Asha Menon", "09:10")]


def test_arrivals_are_listed_from_the_first_to_the_last():
    sign_in("Asha Menon", datetime(2026, 4, 17, 9, 2))
    sign_in("Dev Khanna", datetime(2026, 4, 17, 8, 55))

    assert [name for name, _ in list_arrivals(date(2026, 4, 17))] == ["Dev Khanna", "Asha Menon"]
