"""Helpers shared by the pages: paging, sorting, labels, CSV export."""
import csv
import io
from datetime import date, datetime

from flask import Response, request, url_for

PAGE_SIZE = 25

# status -> (label, icon, colour class). Colour is never the only signal.
STATUS = {
    "SCHEDULED": ("Scheduled", "calendar-event", "info"),
    "IN_PROGRESS": ("In progress", "play-circle", "warn"),
    "COMPLETED": ("Completed", "check-circle", "good"),
    "CANCELLED": ("Cancelled", "x-circle", "muted"),
    "IN_STOCK": ("In stock", "box-seam", "info"),
    "USABLE": ("Usable", "check-circle", "good"),
    "IMPLANTED": ("Implanted", "person-check", "info"),
    "QUARANTINED": ("Quarantined", "pause-circle", "warn"),
    "EXPLANTED": ("Explanted", "box-arrow-up", "muted"),
    "DISCARDED": ("Discarded", "trash", "muted"),
    "BLOCKED_RECALL": ("Blocked: recall", "slash-circle", "bad"),
    "BLOCKED_EXPIRED": ("Blocked: expired", "slash-circle", "bad"),
    "OPEN": ("Open", "exclamation-triangle", "bad"),
    "CLOSED": ("Closed", "check-circle", "muted"),
    "NONE": ("None", "check-circle", "good"),
    "MILD": ("Mild", "dash-circle", "info"),
    "MODERATE": ("Moderate", "exclamation-circle", "warn"),
    "SEVERE": ("Severe", "exclamation-triangle", "bad"),
    "LIFE_THREATENING": ("Life-threatening", "exclamation-octagon", "bad"),
    "ELECTIVE": ("Elective", "calendar", "muted"),
    "URGENT": ("Urgent", "clock", "warn"),
    "EMERGENCY": ("Emergency", "lightning", "bad"),
}

KEEP_UPPER = {"HIP": "Hip", "OTHER": "Other"}


def label(code):
    """LEAD_SURGEON -> Lead surgeon. Codes such as IIa stay as they are."""
    if code in STATUS:
        return STATUS[code][0]
    if isinstance(code, str) and len(code) > 3 and code.replace("_", "").isupper():
        return code.replace("_", " ").capitalize()
    return KEEP_UPPER.get(code, code)


def show(value):
    if value is None or value == "":
        return "–"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return value


def url_with(**changes):
    """The current URL with some query parameters changed."""
    args = {**request.view_args, **request.args.to_dict(), **changes}
    return url_for(request.endpoint, **{k: v for k, v in args.items() if v not in (None, "")})


def like(text):
    """Escape LIKE wildcards so that a search for 50% finds 50%."""
    for char in "\\%_":
        text = text.replace(char, "\\" + char)
    return f"%{text}%"


def page_number():
    page = request.args.get("page", 1, type=int)
    return min(max(page, 1), 100000)


def sorting(columns, default, direction="asc"):
    """Return (key, direction), both checked against fixed lists."""
    key = request.args.get("sort")
    wanted = request.args.get("dir")
    if key not in columns:
        return default, direction
    return key, wanted if wanted in ("asc", "desc") else "asc"


def date_arg(name, default=None):
    try:
        return date.fromisoformat(request.args.get(name, ""))
    except ValueError:
        return default


def csv_response(filename, columns, rows):
    """columns: list of (key, heading)."""
    def cell(value):
        if value is None:
            return ""
        text = str(value)
        # Stop spreadsheets from running a cell as a formula.
        if isinstance(value, str) and text[:1] in "=+-@\t\r" and text:
            return "'" + text
        return text

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([heading for _, heading in columns])
    writer.writerows([[cell(row[key]) for key, _ in columns] for row in rows])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": f'attachment; filename="{filename}-{date.today()}.csv"'})


def init_app(app):
    app.jinja_env.filters.update(label=label, show=show)
    app.jinja_env.globals.update(STATUS=STATUS, url_with=url_with, PAGE_SIZE=PAGE_SIZE,
                                 today=date.today)
