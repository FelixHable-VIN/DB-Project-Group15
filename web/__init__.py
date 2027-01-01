"""Web interface of the implant tracking system (COMP3030, Group 15).

Start from the repository root:  flask --app web run --debug
"""
import secrets

from flask import Flask, render_template, request

from . import db, security, ui
from .config import Config


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config.update(overrides or {})
    if not app.config["SECRET_KEY"]:
        # Without a configured key every restart signs everybody out.
        app.config["SECRET_KEY"] = secrets.token_hex(32)

    db.init_app(app)
    security.init_app(app)
    ui.init_app(app)

    from .views import (analytics, audit, auth, crud, dashboard, followups,
                        lookups, recalls, stock, surgeries)
    for module in (auth, dashboard, crud, surgeries, stock, recalls,
                   followups, analytics, audit, lookups):
        app.register_blueprint(module.bp)

    titles = {400: "Bad request", 403: "No access", 404: "Not found",
              500: "Something went wrong", 503: "Database not available"}
    texts = {
        400: "The form has expired or is incomplete. Go back, reload the page and try again.",
        403: "Your role does not allow this page or action.",
        404: "This record or page does not exist.",
        500: "The error has been written to the server log.",
        503: "The application cannot reach MySQL. Check that the server is running and "
             "that the passwords in app/.env are the ones set in db/04_security.sql.",
    }

    def error_page(code):
        return render_template("error.html", code=code, title=titles[code],
                               text=texts[code]), code

    for code in (400, 403, 404, 500):
        app.register_error_handler(code, lambda e, code=code: error_page(code))
    app.register_error_handler(db.Unavailable, lambda e: error_page(503))

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    return app
