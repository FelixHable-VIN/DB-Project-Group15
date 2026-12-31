import os
import secrets
from functools import wraps

from flask import Flask, abort, redirect, render_template, request, session, url_for

from db import get_connection

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]  # db.py has already loaded .env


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


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template("home.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        # CSRF check: the form must come from our own page
        token = session.get("csrf_token")
        if not token or request.form.get("csrf_token") != token:
            abort(400)
        user = find_user(request.form["username"], request.form["password"])
        if user:
            session.clear()
            session.update(user)
            return redirect(url_for("home"))
        error = "Wrong username or password."
    session.setdefault("csrf_token", secrets.token_hex(16))
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)  # debug is for your own computer only
