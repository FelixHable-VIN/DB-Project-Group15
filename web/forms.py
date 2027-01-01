"""Reading typed values from a submitted form."""
from datetime import date, datetime

from flask import request

from .db import RuleError


def text(name, label, required=True, maxlen=None):
    value = request.form.get(name, "").strip()
    if required and not value:
        raise RuleError(f"{label} is required.")
    if maxlen and len(value) > maxlen:
        raise RuleError(f"{label} can have at most {maxlen} characters.")
    return value or None


def integer(name, label, required=True):
    value = text(name, label, required)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        raise RuleError(f"{label} is not valid.") from None


def day(name, label, required=True):
    value = text(name, label, required)
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise RuleError(f"{label} is not a valid date.") from None


def moment(name, label):
    try:
        return datetime.fromisoformat(text(name, label)).replace(tzinfo=None)
    except ValueError:
        raise RuleError(f"{label} is not a valid date and time.") from None


def choice(name, label, allowed, required=True):
    value = text(name, label, required)
    if value is not None and value not in allowed:
        raise RuleError(f"{label} is not valid.")
    return value


def ids(name):
    """All values of a repeated field as unique integers, in order."""
    values = [v for v in request.form.getlist(name) if v]
    try:
        return list(dict.fromkeys(int(v) for v in values))
    except ValueError:
        raise RuleError("A selected record is not valid.") from None
