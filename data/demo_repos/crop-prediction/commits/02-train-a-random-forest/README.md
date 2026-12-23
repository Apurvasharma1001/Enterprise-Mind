# Crop Prediction

Recommends crops for a field from its soil and weather, for the field officers of TechNova's farm
advice pilot.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Data

The project learns from the
[Crop Recommendation Dataset](https://www.kaggle.com/datasets/atharvaingle/crop-recommendation-dataset)
on Kaggle. It has 100 rows for each of 22 crops, with the nitrogen, phosphorus and potassium in
the soil, the temperature, the humidity, the pH and the rainfall. It was put together from
rainfall, climate and fertilizer figures for India, so its rows are not measurements of real
fields.

That file stays out of git. Download it with the kaggle tool, which needs an API token from your
Kaggle account:

```bash
pip install -r requirements-dev.txt
bash scripts/download_data.sh
```

## Explore it

`notebooks/explore_crops.ipynb` shows the rows per crop, what each crop needs and which
measurements move together:

```bash
jupyter lab notebooks/explore_crops.ipynb
```

## Train it

```bash
python -m crop_prediction.train
```

This fits a random forest to every row and saves it as `models/crop_model.joblib`, which stays out
of git as well.

## Test it

```bash
pytest
```

The tests use made-up fields, so they need no download.
