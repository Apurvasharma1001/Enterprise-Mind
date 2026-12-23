# Crop Prediction

Recommends crops for a field from its soil and weather, for the field officers of TechNova's farm
advice pilot.

> This repository is demo data for EnterpriseMind. TechNova and the people in its history are
> fictional.

## Use it

Download the data and train the model, as described below. Then start the page for field officers:

```bash
streamlit run app.py
```

Or give the measurements of a field on the command line:

```bash
python -m crop_prediction.recommend --N 90 --P 42 --K 43 --ph 6.5 \
    --temperature 21 --humidity 82 --rainfall 203
```

Both show up to three crops, each with the share of the model's trees that chose it. The share
tells how clear the choice is, not how good the harvest will be. Both also warn about a value
outside the data that the model learned from, because the model answers for any numbers.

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

`data/farm_rainfall.csv` holds the usual rainfall of the five trial farms, in millimeters per
month. The page fills it in for fields near one of them. The farms and their figures are made up
for this demo.

For the yield estimate (#5), a notebook explores the
[Paddy Dataset](https://archive.ics.uci.edu/dataset/1186/paddy+dataset) of the UCI Machine Learning
Repository: 2,790 records of paddy fields with their variety, soil, weather and yield. No model
uses it yet. Download the zip file from that page by hand and put its `paddydataset.csv` into
`data/`.

## Explore it

- `notebooks/explore_crops.ipynb` shows the rows per crop, what each crop needs and which
  measurements move together.
- `notebooks/paddy_yield.ipynb` compares the yield per hectare of paddy fields between varieties,
  soils and amounts of rain.

```bash
jupyter lab notebooks
```

## Train it

```bash
python -m crop_prediction.train
```

This fits a random forest to every row and saves it as `models/crop_model.joblib`, which stays out
of git as well.

## Measure it

```bash
python -m crop_prediction.evaluate
```

This trains on four fifths of the rows and predicts the rest, five times over, so each row is
predicted by a forest that has not seen it. It prints the share of right answers and the crops that
get mixed up. The rows are tidier than real fields, so expect more mistakes on a real farm.

## Test it

```bash
pytest
```

The tests use made-up fields, so they need no download.

## Status

- [x] Recommend crops from the command line
- [x] Measure the model on fields it has not seen
- [x] A page for field officers
- [x] The rainfall of the trial farms
- [x] Warnings about values the model has never seen
- [ ] A yield estimate for paddy fields
- [ ] Reasons for a recommendation
