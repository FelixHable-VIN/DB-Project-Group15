from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from .. import security

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard.index"))
    username = request.form.get("username", "").strip()
    if request.method == "POST":
        user = security.verify_login(username, request.form.get("password", ""))
        if user:
            security.log_in(user["user_id"])
            return redirect(security.safe_next(request.args.get("next")))
        flash("Wrong username or password, or the account is inactive.", "error")
    return render_template("login.html", username=username)


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
