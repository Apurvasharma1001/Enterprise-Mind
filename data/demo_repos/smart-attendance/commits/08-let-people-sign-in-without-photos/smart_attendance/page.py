"""The page for the trainer: flask --app smart_attendance.page run"""

from datetime import date, datetime

from flask import Flask, redirect, render_template, request, url_for
from werkzeug import Response

from smart_attendance.attendance import list_arrivals, sign_in

app = Flask(__name__)


@app.get("/")
def show_today() -> str:
    today = date.today()
    return render_template("today.html", day=today, arrivals=list_arrivals(today))


@app.get("/sign-in")
def show_form() -> str:
    return render_template("sign_in.html")


@app.post("/sign-in")
def sign_in_by_hand() -> Response:
    # Without this, a second space would make another person out of the same name.
    name = " ".join(request.form["name"].split())
    if name:
        sign_in(name, datetime.now())
    return redirect(url_for("show_today"))
