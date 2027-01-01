import json

from flask import Blueprint, render_template, request

from .. import db
from ..security import require
from ..ui import PAGE_SIZE, date_arg, page_number

bp = Blueprint("audit", __name__, url_prefix="/audit")


def changes(row):
    """Fields that differ between the old and the new version of a record."""
    old = json.loads(row["old_data"]) if row["old_data"] else {}
    new = json.loads(row["new_data"]) if row["new_data"] else {}
    return [(key, old.get(key), new.get(key)) for key in sorted({**old, **new})
            if old.get(key) != new.get(key)]


@bp.get("")
@require("audit.read")
def index():
    parts, params = ["1 = 1"], []
    table, action = request.args.get("table", ""), request.args.get("action", "")
    if table:
        parts.append("a.table_name = ?")
        params.append(table)
    if action in ("INSERT", "UPDATE", "DELETE"):
        parts.append("a.action = ?")
        params.append(action)
    record = request.args.get("record", "")
    if record.isdigit():
        parts.append("a.record_id = ?")
        params.append(int(record))
    date_from, date_to = date_arg("from"), date_arg("to")
    # A range on changed_at lets MySQL read only the partitions it needs.
    if date_from:
        parts.append("a.changed_at >= ?")
        params.append(date_from)
    if date_to:
        parts.append("a.changed_at < ? + INTERVAL 1 DAY")
        params.append(date_to)
    condition = " FROM audit_log a WHERE " + " AND ".join(parts)
    total = db.value("SELECT COUNT(*)" + condition, params)
    page = page_number()
    rows = db.query(
        "SELECT a.*, (SELECT u.username FROM app_user u WHERE u.user_id = a.app_user_id) "
        "AS username" + condition + " ORDER BY a.changed_at DESC, a.audit_id DESC "
        "LIMIT ? OFFSET ?", params + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
    for row in rows:
        row["changes"] = changes(row)
    return render_template(
        "audit.html", rows=rows, total=total, page=page, table=table, action=action,
        record=record, date_from=date_from, date_to=date_to,
        tables=[r["table_name"] for r in
                db.query("SELECT DISTINCT table_name FROM audit_log ORDER BY table_name")])
