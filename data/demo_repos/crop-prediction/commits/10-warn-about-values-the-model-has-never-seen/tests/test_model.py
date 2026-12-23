from crop_prediction.dataset import CROP, FEATURES
from crop_prediction.model import describe_unseen_values, train_model


def test_a_field_gets_the_crop_of_similar_fields(crops):
    rice_field = crops[crops[CROP] == "rice"][FEATURES].head(1)

    assert train_model(crops).forest.predict(rice_field).tolist() == ["rice"]


def test_training_twice_gives_the_same_forest(crops):
    first, second = train_model(crops).forest, train_model(crops).forest

    fields = crops[FEATURES]
    assert (first.predict_proba(fields) == second.predict_proba(fields)).all()


def test_a_value_outside_the_training_data_is_described_with_the_known_range(crops):
    rice_field = crops[crops[CROP] == "rice"][FEATURES].iloc[0].to_dict()

    unseen_values = describe_unseen_values(train_model(crops), {**rice_field, "ph": 65})

    assert unseen_values == ["ph is 65, but the model only knows 6.4 to 8.2"]


def test_values_at_the_edges_of_the_training_data_are_known(crops):
    model = train_model(crops)

    assert describe_unseen_values(model, model.ranges.loc["min"].to_dict()) == []
    assert describe_unseen_values(model, model.ranges.loc["max"].to_dict()) == []
