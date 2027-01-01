from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .. import db, forms, services
from ..db import RuleError
from ..entities import options
from ..security import can, check, require
from ..ui import csv_response, like, sorting

bp = Blueprint("recalls", __name__, url_prefix="/recalls")

CLASSES = ("I", "II", "III")
COLUMNS = {"reference_no": "Reference", "title": "Title", "vendor": "Vendor",
           "recall_class": "Class", "issued_date": "Issued", "lots": "Lots",
           "implanted": "Implanted items", "state": "Status"}
IMPACT_COLUMNS = [
    ("mrn", "MRN"), ("patient_first_name", "First name"), ("patient_last_name", "Last name"),
    ("patient_phone", "Phone"), ("product_name", "Product"), ("lot_number", "Lot"),
    ("serial_number", "Serial no."), ("item_status", "Item status"),
    ("surgery_date", "Surgery"), ("department_code", "Department"),
    ("lead_surgeon", "Lead surgeon"), ("last_follow_up", "Last follow-up"),
    ("last_severity", "Severity")]


@bp.get("")
@require("recall.read")
def index():
    parts, params = ["1 = 1"], []
    state, cls = request.args.get("state", ""), request.args.get("class", "")
    if state in ("OPEN", "CLOSED"):
        parts.append("r.closed_date IS " + ("NULL" if state == "OPEN" else "NOT NULL"))
    if cls in CLASSES:
        parts.append("r.recall_class = ?")
        params.append(cls)
    search = request.args.get("q", "").strip()
    if search:
        parts.append("(r.reference_no LIKE ? OR r.title LIKE ? OR v.name LIKE ? OR EXISTS "
                     "(SELECT 1 FROM recall_lot rl JOIN lot l ON l.lot_id = rl.lot_id "
                     "WHERE rl.recall_id = r.recall_id AND l.lot_number LIKE ?))")
        params += [like(search)] * 4
    sort, direction = sorting(COLUMNS, "issued_date", "desc")
    rows = db.query(
        "SELECT r.recall_id, r.reference_no, r.title, v.name AS vendor, r.recall_class, "
        "r.issued_date, IF(r.closed_date IS NULL, 'OPEN', 'CLOSED') AS state, "
        "(SELECT COUNT(*) FROM recall_lot rl WHERE rl.recall_id = r.recall_id) AS lots, "
        "(SELECT COUNT(*) FROM recall_lot rl JOIN implant_item i ON i.lot_id = rl.lot_id "
        "WHERE rl.recall_id = r.recall_id AND i.surgery_id IS NOT NULL) AS implanted "
        "FROM recall r JOIN vendor v ON v.vendor_id = r.vendor_id "
        f"WHERE {' AND '.join(parts)} ORDER BY {sort} {direction}, r.recall_id", params)
    return render_template("recalls/list.html", rows=rows, columns=COLUMNS, sort=sort,
                           direction=direction, state=state, cls=cls, classes=CLASSES,
                           search=search)


def load(recall_id):
    row = db.one("SELECT r.*, v.name AS vendor, IF(r.closed_date IS NULL, 'OPEN', 'CLOSED') "
                 "AS state FROM recall r JOIN vendor v ON v.vendor_id = r.vendor_id "
                 "WHERE r.recall_id = ?", (recall_id,))
    if row is None:
        abort(404)
    return row


def lots_of(recall_id):
    return db.query(
        "SELECT l.lot_id, l.lot_number, p.name AS product, l.expiry_date, "
        "COUNT(i.item_id) AS items, COALESCE(SUM(i.surgery_id IS NOT NULL), 0) AS implanted, "
        "COALESCE(SUM(i.status = 'IN_STOCK'), 0) AS in_stock, "
        "COALESCE(SUM(i.status = 'QUARANTINED'), 0) AS quarantined "
        "FROM recall_lot rl JOIN lot l ON l.lot_id = rl.lot_id "
        "JOIN product p ON p.product_id = l.product_id "
        "LEFT JOIN implant_item i ON i.lot_id = l.lot_id WHERE rl.recall_id = ? "
        "GROUP BY l.lot_id, l.lot_number, p.name, l.expiry_date ORDER BY l.lot_number",
        (recall_id,))


@bp.get("/<int:recall_id>")
@require("recall.read")
def detail(recall_id):
    row = load(recall_id)
    impact = services.recall_impact(recall_id) if can("recall.patients") else []
    for item in impact:
        item["waiting"] = (item["last_follow_up"] is None
                           or item["last_follow_up"] < row["issued_date"])
    if request.args.get("format") == "csv":
        check("recall.patients")
        return csv_response(f"recall-{recall_id}", IMPACT_COLUMNS, impact)
    lots = lots_of(recall_id)
    return render_template(
        "recalls/detail.html", row=row, impact=impact, lots=lots,
        patients=len({i["patient_id"] for i in impact}),
        waiting=len({i["patient_id"] for i in impact if i["waiting"]}),
        in_stock=sum(lot["in_stock"] for lot in lots),
        quarantined=sum(lot["quarantined"] for lot in lots))


@bp.route("/new", methods=["GET", "POST"])
@bp.route("/<int:recall_id>/edit", methods=["GET", "POST"])
@require("recall.write")
def edit(recall_id=None):
    row = load(recall_id) if recall_id else None
    if request.method == "POST":
        current, lot_ids = request.form, []
        try:
            lot_ids = forms.ids("lot_id")
            data = {
                "vendor_id": forms.integer("vendor_id", "Vendor"),
                "reference_no": forms.text("reference_no", "Reference", maxlen=30),
                "title": forms.text("title", "Title", maxlen=200),
                "reason": forms.text("reason", "Reason", maxlen=5000),
                "recall_class": forms.choice("recall_class", "Class", CLASSES),
                "issued_date": forms.day("issued_date", "Issued on"),
                "closed_date": forms.day("closed_date", "Closed on", False),
            }
            recall_id = services.save_recall(data, lot_ids, recall_id)
            flash("The recall was saved.", "success")
            return redirect(url_for("recalls.detail", recall_id=recall_id))
        except RuleError as exc:
            flash(str(exc), "error")
    elif row:
        current, lot_ids = row, [lot["lot_id"] for lot in lots_of(recall_id)]
    else:
        current, lot_ids = {"issued_date": date.today()}, []
    lots = []
    for lot_id in lot_ids:
        lot = db.one("SELECT l.lot_id AS id, CONCAT(l.lot_number, ' · ', p.name) AS text "
                     "FROM lot l JOIN product p ON p.product_id = l.product_id "
                     "WHERE l.lot_id = ?", (lot_id,))
        if lot:
            lots.append(lot)
    return render_template("recalls/form.html", row=row, current=current, lots=lots,
                           vendors=options("vendor"), classes=CLASSES,
                           ), 422 if request.method == "POST" else 200


@bp.post("/<int:recall_id>/quarantine")
@require("stock.write")
def quarantine(recall_id):
    load(recall_id)
    count = services.quarantine_recalled(recall_id)
    flash(f"{count} item{'' if count == 1 else 's'} moved to quarantine.", "success")
    return redirect(url_for("recalls.detail", recall_id=recall_id))


@bp.post("/<int:recall_id>/close")
@require("recall.write")
def close(recall_id):
    load(recall_id)
    try:
        with db.friendly_errors():
            db.execute("UPDATE recall SET closed_date = CURDATE() "
                       "WHERE recall_id = ? AND closed_date IS NULL", (recall_id,))
        flash("The recall was closed.", "success")
    except RuleError as exc:
        flash(str(exc), "error")
    return redirect(url_for("recalls.detail", recall_id=recall_id))
