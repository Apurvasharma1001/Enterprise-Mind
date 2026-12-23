"""Who arrived on which day, and when."""

import sqlite3
from contextlib import closing
from datetime import date, datetime

from smart_attendance.personal_data import ATTENDANCE_FILE


def open_attendance() -> sqlite3.Connection:
    """Open the attendance file, with an empty table when it is used for the first time."""
    attendance = sqlite3.connect(ATTENDANCE_FILE)
    attendance.execute(
        "CREATE TABLE IF NOT EXISTS arrivals"
        " (day TEXT, name TEXT, arrived_at TEXT, PRIMARY KEY (day, name))"
    )
    return attendance


def sign_in(name: str, arrival: datetime) -> bool:
    """Note an arrival, and tell whether it is the first one of this person that day."""
    with closing(open_attendance()) as attendance, attendance:
        added = attendance.execute(
            "INSERT OR IGNORE INTO arrivals VALUES (?, ?, ?)",
            (arrival.date().isoformat(), name, arrival.strftime("%H:%M")),
        )
        return added.rowcount == 1


def list_arrivals(day: date) -> list[tuple[str, str]]:
    """Give the name and arrival time of everybody who came that day, the first one first."""
    with closing(open_attendance()) as attendance:
        return attendance.execute(
            "SELECT name, arrived_at FROM arrivals WHERE day = ? ORDER BY arrived_at, name",
            (day.isoformat(),),
        ).fetchall()
