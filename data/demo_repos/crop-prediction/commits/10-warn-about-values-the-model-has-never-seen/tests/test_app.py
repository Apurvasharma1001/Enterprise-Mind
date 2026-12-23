import joblib
import pytest
from streamlit.testing.v1 import AppTest

from crop_prediction.model import train_model

# The page shows its inputs in this order: the soil on the left, then the weather.
RICE_FIELD = [80, 45, 40, 6.4, 24, 82, 230]


@pytest.fixture
def page(crops, tmp_path, monkeypatch) -> AppTest:
    model_file = tmp_path / "crop_model.joblib"
    joblib.dump(train_model(crops), model_file)
    monkeypatch.setattr("crop_prediction.model.MODEL_FILE", model_file)
    return AppTest.from_file("../app.py", default_timeout=30).run()


def test_page_recommends_crops_for_the_measurements(page):
    for number_input, value in zip(page.number_input, RICE_FIELD, strict=True):
        number_input.set_value(value)
    page.button[0].click().run()

    assert not page.exception
    [recommendation] = page.markdown
    assert recommendation.value == "**rice**: 100% of the model's trees chose it"


def test_page_warns_about_a_value_the_model_has_never_seen(page):
    page.number_input[3].set_value(65)
    page.button[0].click().run()

    assert page.warning[0].value == "ph is 65, but the model only knows 6.4 to 8.2"


def test_choosing_a_farm_and_a_month_fills_in_the_rainfall(page):
    page.selectbox[0].select("Coast farm").run()
    page.selectbox[1].select("June").run()

    assert page.number_input[-1].label == "Rainfall (mm)"
    assert page.number_input[-1].value == 286


def test_page_asks_for_a_training_when_there_is_no_model(tmp_path, monkeypatch):
    monkeypatch.setattr("crop_prediction.model.MODEL_FILE", tmp_path / "missing.joblib")

    page = AppTest.from_file("../app.py", default_timeout=30).run()

    assert "python -m crop_prediction.train" in page.error[0].value
    assert not page.number_input
