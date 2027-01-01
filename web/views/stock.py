from flask import Blueprint, flash, redirect, render_template, request, url_for

from .. import db, services
from ..db import RuleError
from ..entities import options
from ..security import require, safe_next
from ..ui import PAGE_SIZE, csv_response, like, page_number, sorting

bp = Blueprint("stock", __name__, url_prefix="/stock")

STATES = ("USABLE", "BLOCKED_RECALL", "BLOCKED_EXPIRED", "QUARANTINED",
          "IMPLANTED", "EXPLANTED", "DISCARDED")
COLUMNS = {"serial_number": "Serial no.", "product_name": "Product", "vendor_name": "Vendor",
           "lot_number": "Lot", "expiry_date": "Expires", "usability": "Status"}


@bp.get("")
@require("stock.read")
def index():
    counts = {r["usability"]: r["n"] for r in db.query(
        "SELECT usability, COUNT(*) AS n FROM v_implant_item_state GROUP BY usability")}
    products = db.query(
        "SELECT product_id, product_name, vendor_name, "
        "SUM(usability = 'USABLE') AS usable, SUM(usability = 'QUARANTINED') AS quarantined, "
        "SUM(usability LIKE 'BLOCKED%') AS blocked, SUM(usability = 'IMPLANTED') AS implanted, "
        "MIN(CASE WHEN usability = 'USABLE' THEN expiry_date END) AS next_expiry "
        "FROM v_implant_item_state GROUP BY product_id, product_name, vendor_name "
        "ORDER BY usable, product_name")
    expiring = db.query("SELECT * FROM v_stock_expiring_90d ORDER BY expiry_date")
    return render_template("stock/index.html", counts=counts, products=products,
                           expiring=expiring)


@bp.get("/items")
@require("stock.read")
def items():
    parts, params = ["1 = 1"], []
    state = request.args.get("state", "")
    if state in STATES:
        parts.append("usability = ?")
        params.append(state)
    product = request.args.get("product", "")
    if product.isdigit():
        parts.append("product_id = ?")
        params.append(int(product))
    search = request.args.get("q", "").strip()
    if search:
        parts.append("(serial_number LIKE ? OR lot_number LIKE ? OR product_name LIKE ?)")
        params += [like(search)] * 3
    condition = " FROM v_implant_item_state WHERE " + " AND ".join(parts)
    sort, direction = sorting(COLUMNS, "expiry_date")
    sql = (f"SELECT item_id, lot_id, product_id, status, in_open_recall, {', '.join(COLUMNS)}"
           f"{condition} ORDER BY {sort} {direction}, item_id")
    if request.args.get("format") == "csv":
        return csv_response("stock", list(COLUMNS.items()), db.query(sql, params))
    total = db.value("SELECT COUNT(*)" + condition, params)
    page = page_number()
    rows = db.query(sql + " LIMIT ? OFFSET ?", params + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
    return render_template("stock/items.html", rows=rows, total=total, page=page, sort=sort,
                           direction=direction, columns=COLUMNS, state=state, product=product,
                           search=search, states=STATES, products=options("product"))


@bp.post("/items/<int:item_id>/move")
@require("stock.write")
def move(item_id):
    try:
        status = request.form.get("status", "")
        serial = services.move_item(item_id, status)
        done = {"IN_STOCK": "is back in stock", "QUARANTINED": "is now in quarantine",
                "DISCARDED": "was discarded"}[status]
        flash(f"Item {serial} {done}.", "success")
    except RuleError as exc:
        flash(str(exc), "error")
    back = request.form.get("next")
    return redirect(safe_next(back) if back else url_for("stock.items"))
