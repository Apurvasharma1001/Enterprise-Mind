from datetime import datetime, timedelta

import pytest

from smart_attendance.attendance import sign_in
from smart_attendance.page import app


@pytest.fixture
def browser(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return app.test_client()


def test_the_page_shows_who_arrived_today(browser):
    sign_in("Asha Menon", datetime.now())

    assert "Asha Menon" in browser.get("/").text


def test_the_page_leaves_out_other_days(browser):
    sign_in("Asha Menon", datetime.now() - timedelta(days=1))

    assert "Nobody has signed in yet" in browser.get("/").text
