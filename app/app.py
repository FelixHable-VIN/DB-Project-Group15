import os
import re
import secrets
from datetime import date
from functools import wraps

import mysql.connector
from flask import Flask, abort, redirect, render_template, request, session, url_for

from db import get_connection

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]  # db.py has already loaded .env


AES_KEY = os.environ["AES_KEY"]
NID_PEPPER = os.environ["NID_PEPPER"]


@app.before_request
def csrf_protect():
    """Every POST must carry the token that our own page put in the form."""
    if request.method == "POST":
        token = session.get("csrf_token")
        if not token or request.form.get("csrf_token") != token:
            abort(400)
    session.setdefault("csrf_token", secrets.token_hex(16))


def find_user(username, password):
    """Return the user's row if the login is correct, otherwise None."""
    connection = get_connection("auth")
    try:
        cursor = connection.cursor(prepared=True, dictionary=True)
        # %s placeholders: input is sent as data, never run as SQL
        cursor.execute(
            """SELECT user_id, username, app_role
               FROM app_user
               WHERE username = %s
                 AND password_hash = SHA2(CONCAT(password_salt, %s), 256)
                 AND is_active = TRUE""",
            (username, password),
        )
        user = cursor.fetchone()
        if user:
            cursor.execute(
                "UPDATE app_user SET last_login = NOW() WHERE user_id = %s",
                (user["user_id"],),
            )
            connection.commit()
        return user
    finally:
        connection.close()


def role_required(*roles):
    """Allow the page only for logged-in users who have one of these roles."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session["app_role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


def show_table(title, query):
    """Run a fixed query with the MySQL account of the user's role."""
    connection = get_connection(session["app_role"])
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        connection.close()
    return render_template("table.html", title=title, rows=rows)


@app.route("/stock")
@role_required("admin", "surgeon", "stock_clerk", "quality_officer")
def stock():
    return show_table("Stock expiring in 90 days",
                      "SELECT * FROM v_stock_expiring_90d ORDER BY days_left")


@app.route("/recalls")
@role_required("admin", "surgeon", "quality_officer")
def recalls():
    return show_table("Recall impact", "SELECT * FROM v_recall_impact")


def open_patient_db():
    connection = get_connection(session["app_role"])
    cursor = connection.cursor()
    cursor.execute("SET SESSION block_encryption_mode = 'aes-256-cbc'")
    cursor.close()
    return connection


def add_patient(form):
    """Encrypt the national ID and insert one patient. Returns a message."""
    mrn = form["mrn"].strip()
    nid = form["national_id"].strip()
    if not re.fullmatch(r"MRN[0-9]{7}", mrn):
        return "MRN must be MRN followed by 7 digits."
    if not re.fullmatch(r"[0-9]{12}", nid):
        return "National ID must be 12 digits."
    try:
        born = date.fromisoformat(form["date_of_birth"])
    except ValueError:
        return "Invalid date of birth."
    if not date(1900, 1, 1) <= born <= date.today():
        return "Invalid date of birth."

    iv = secrets.token_hex(16)  # new random IV for every patient
    connection = open_patient_db()
    try:
        cursor = connection.cursor(prepared=True)
        cursor.execute(
            """INSERT INTO patient (mrn, national_id_enc, national_id_iv,
                   national_id_hash, first_name, last_name, date_of_birth, sex)
               VALUES (%s,
                   AES_ENCRYPT(%s, UNHEX(SHA2(%s, 256)), UNHEX(%s)),
                   UNHEX(%s),
                   UNHEX(SHA2(CONCAT(%s, %s), 256)),
                   %s, %s, %s, %s)""",
            (mrn, nid, AES_KEY, iv, iv, NID_PEPPER, nid,
             form["first_name"].strip(), form["last_name"].strip(),
             born.isoformat(), form["sex"]),
        )
        connection.commit()
        return "Patient added."
    except mysql.connector.IntegrityError:
        return "That MRN or national ID already exists."
    except mysql.connector.Error:
        return "The database rejected these values."
    finally:
        connection.close()


def search_patient(nid):
    """Find by hash, then decrypt only the matching row."""
    connection = open_patient_db()
    try:
        cursor = connection.cursor(prepared=True, dictionary=True)
        cursor.execute(
            """SELECT mrn, first_name, last_name, date_of_birth,
                   CAST(AES_DECRYPT(national_id_enc, UNHEX(SHA2(%s, 256)),
                        national_id_iv) AS CHAR) AS national_id
               FROM patient
               WHERE national_id_hash = UNHEX(SHA2(CONCAT(%s, %s), 256))""",
            (AES_KEY, NID_PEPPER, nid),
        )
        return cursor.fetchone()
    finally:
        connection.close()


@app.route("/patients", methods=["GET", "POST"])
@role_required("admin")
def patients():
    message = patient = None
    if request.method == "POST":
        if request.form["action"] == "add":
            message = add_patient(request.form)
        else:
            patient = search_patient(request.form["national_id"].strip())
            if not patient:
                message = "No patient found."
    return render_template("patients.html", message=message, patient=patient)


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        user = find_user(request.form["username"], request.form["password"])
        if user:
            session.clear()
            session.update(user)
            return redirect(url_for("home"))
        error = "Wrong username or password."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)  # debug is for your own computer only
