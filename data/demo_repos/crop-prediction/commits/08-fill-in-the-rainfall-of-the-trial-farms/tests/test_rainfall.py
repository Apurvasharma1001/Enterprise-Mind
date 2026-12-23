import calendar

from crop_prediction.rainfall import load_farm_rainfall


def test_every_trial_farm_has_the_rainfall_of_every_month():
    rainfall = load_farm_rainfall()

    assert rainfall.columns.tolist() == calendar.month_name[1:]
    # A missing value is not a number, and that is never 0 or more.
    assert (rainfall >= 0).all(axis=None)
