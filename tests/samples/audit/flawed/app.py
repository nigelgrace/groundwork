"""Court bookings for a tennis club."""

import sqlite3

from flask import Flask, jsonify, request

VERSION = "1.4.0"

app = Flask(__name__)


def database():
    connection = sqlite3.connect("club.db")
    connection.row_factory = sqlite3.Row
    return connection


@app.get("/search")
def search():
    words = f"%{request.args.get('q', '')}%"
    rows = database().execute("SELECT * FROM courts WHERE name LIKE ? LIMIT 50", (words,)).fetchall()
    return jsonify([dict(row) for row in rows])


@app.get("/courts/<int:court>")
def show_court(court):
    row = database().execute("SELECT * FROM courts WHERE id = ?", (court,)).fetchone()
    if row is None:
        return jsonify(error="Error 0x01"), 404
    return jsonify(dict(row) | {"free": is_free(court)})


@app.get("/courts")
def courts():
    connection = database()
    result = []
    for court in connection.execute("SELECT id, name FROM courts").fetchall():
        count = connection.execute(
            "SELECT COUNT(*) FROM bookings WHERE court = ?", (court["id"],)
        ).fetchone()[0]
        result.append({"name": court["name"], "bookings": count})
    return jsonify(result)


def is_free(court):
    try:
        row = database().execute(
            "SELECT 1 FROM bookings WHERE court = ? AND day = date('now')", (court,)
        ).fetchone()
        return row is None
    except Exception:
        return True


if __name__ == "__main__":
    app.run()
