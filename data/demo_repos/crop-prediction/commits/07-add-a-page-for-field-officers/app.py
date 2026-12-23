"""The page for field officers: streamlit run app.py"""

import joblib
import streamlit as st

from crop_prediction.model import MODEL_FILE
from crop_prediction.recommend import recommend_crops

st.title("Which crops suit this field?")

if not MODEL_FILE.exists():
    st.error("No model has been trained yet. Run: python -m crop_prediction.train")
    st.stop()

with st.form("field"):
    soil, weather = st.columns(2)
    field = {
        "N": soil.number_input("Nitrogen (N)", min_value=0.0, value=50.0),
        "P": soil.number_input("Phosphorus (P)", min_value=0.0, value=50.0),
        "K": soil.number_input("Potassium (K)", min_value=0.0, value=50.0),
        "ph": soil.number_input("pH", min_value=0.0, value=6.5),
        "temperature": weather.number_input("Temperature (°C)", value=25.0),
        "humidity": weather.number_input("Humidity (%)", min_value=0.0, value=70.0),
        "rainfall": weather.number_input("Rainfall (mm)", min_value=0.0, value=100.0),
    }
    submitted = st.form_submit_button("Recommend crops")

if submitted:
    for crop, share in recommend_crops(joblib.load(MODEL_FILE), field).items():
        st.write(f"**{crop}**: {share:.0%} of the model's trees chose it")
