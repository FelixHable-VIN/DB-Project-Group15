"""Login state, role checks and CSRF protection.

Kept in one place so that the backend can replace it: the pages only use
g.user, can(), require() and the csrf_token() template function.
"""
import hmac
import secrets
from functools import wraps
from urllib.parse import urlsplit

from flask import abort, g, redirect, request, session, url_for

from . import db

ADMIN, SURGEON, CLERK, QUALITY = "admin", "surgeon", "stock_clerk", "quality_officer"
ALL = (ADMIN, SURGEON, CLERK, QUALITY)

ROLE_LABELS = {ADMIN: "Administrator", SURGEON: "Surgeon",
               CLERK: "Stock clerk", QUALITY: "Quality officer"}

# Follows the privilege table in section 2.6 of the design document.
PERMISSIONS = {
    "master.read": (ADMIN, SURGEON),               # departments, staff, rooms
    "master.write": (ADMIN,),
    "master.delete": (ADMIN,),
    "patient.read": (ADMIN, SURGEON),
    "patient.write": (ADMIN,),
    "patient.delete": (ADMIN,),
    "catalog.read": ALL,                           # vendors, products, lots
    "catalog.write": (ADMIN, CLERK),
    "catalog.delete": (ADMIN,),
    "stock.read": ALL,
    "stock.write": (ADMIN, CLERK),
    "stock.delete": (ADMIN,),
    "surgery.read": (ADMIN, SURGEON),
    "surgery.write": (ADMIN, SURGEON),
    "surgery.delete": (ADMIN,),
    "followup.read": (ADMIN, SURGEON),
    "followup.write": (ADMIN, SURGEON),
    "recall.read": ALL,
    "recall.write": (ADMIN, QUALITY),
    "recall.patients": (ADMIN, SURGEON, QUALITY),  # no patient data for stock
    "analytics.read": (ADMIN, SURGEON, QUALITY),
    "audit.read": (ADMIN, QUALITY),
    "user.read": (ADMIN,),
    "user.write": (ADMIN,),
    "user.delete": (ADMIN,),
}


def can(permission):
    return bool(g.get("user")) and g.user["app_role"] in PERMISSIONS[permission]


def require(permission):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            check(permission)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def check(permission):
    if not can(permission):
        abort(403)


def verify_login(username, password):
    """Return the user row if the password matches. The hash is computed by MySQL."""
    return db.one(
        "SELECT user_id FROM app_user WHERE username = ? AND is_active "
        "AND password_hash = SHA2(CONCAT(password_salt, ?), 256)", (username, password))


def log_in(user_id):
    session.clear()
    session["user_id"] = user_id
    db.execute("UPDATE app_user SET last_login = NOW() WHERE user_id = ?", (user_id,))


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(32)
    return session["csrf"]


def safe_next(target):
    """Accept only paths of this site as a redirect target."""
    if target and target.startswith("/") and "\\" not in target:
        parts = urlsplit(target)
        if not parts.scheme and not parts.netloc and not target.startswith("//"):
            return target
    return url_for("dashboard.index")


def init_app(app):
    @app.before_request
    def load_user():
        g.user = None
        if request.endpoint == "static":
            return None
        if session.get("user_id"):
            # Read on every request, so a deactivated account or a changed
            # role takes effect immediately.
            user = db.one("SELECT user_id, username, app_role, staff_id FROM app_user "
                          "WHERE user_id = ? AND is_active", (session["user_id"],))
            db.close()                 # the next query uses the role's account
            g.user = user
            if user is None:
                session.clear()
            elif user["staff_id"] and can("master.read"):
                user["staff_name"] = db.value(
                    "SELECT CONCAT(first_name, ' ', last_name) FROM staff WHERE staff_id = ?",
                    (user["staff_id"],))
        if request.method == "POST":
            sent = request.form.get("csrf_token", "")
            if not hmac.compare_digest(sent.encode(), csrf_token().encode()):
                abort(400)
        if g.user is None and request.endpoint != "auth.login":
            target = request.full_path.rstrip("?") if request.method == "GET" else None
            return redirect(url_for("auth.login", next=target))
        return None

    app.jinja_env.globals.update(can=can, csrf_token=csrf_token, ROLE_LABELS=ROLE_LABELS)
