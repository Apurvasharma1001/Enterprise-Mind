"""The page for the trainer: flask --app smart_attendance.page run"""

from datetime import date

from flask import Flask, render_template

from smart_attendance.attendance import list_arrivals

app = Flask(__name__)


@app.get("/")
def show_today() -> str:
    today = date.today()
    return render_template("today.html", day=today, arrivals=list_arrivals(today))
