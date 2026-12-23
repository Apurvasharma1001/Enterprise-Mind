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


def test_a_name_typed_on_the_page_is_signed_in(browser):
    answer = browser.post("/sign-in", data={"name": " Dev  Khanna "}, follow_redirects=True)

    assert "Dev Khanna" in answer.text


def test_an_empty_name_is_not_signed_in(browser):
    answer = browser.post("/sign-in", data={"name": " "}, follow_redirects=True)

    assert "Nobody has signed in yet" in answer.text


def test_a_typed_name_is_shown_as_plain_text(browser):
    answer = browser.post("/sign-in", data={"name": "<b>Dev</b>"}, follow_redirects=True)

    assert "&lt;b&gt;Dev&lt;/b&gt;" in answer.text
