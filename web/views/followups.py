from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import db, forms, services
from ..db import RuleError
from ..entities import options
from ..security import require
from ..ui import PAGE_SIZE, csv_response, date_arg, like, page_number, sorting

bp = Blueprint("followups", __name__, url_prefix="/follow-ups")

COLUMNS = {
    "visit_date": ("Visit", "f.visit_date"),
    "patient": ("Patient", "CONCAT(p.last_name, ' ', p.first_name)"),
    "procedure_name": ("Procedure", "s.procedure_name"),
    "complication": ("Complication", "c.name"),
    "severity": ("Severity", "f.severity"),
    "revision_required": ("Revision", "f.revision_required"),
    "recorder": ("Recorded by", "CONCAT(st.first_name, ' ', st.last_name)"),
}
SOURCE = (" FROM follow_up f JOIN surgery s ON s.surgery_id = f.surgery_id "
          "JOIN patient p ON p.patient_id = s.patient_id "
          "JOIN staff st ON st.staff_id = f.recorded_by "
          "LEFT JOIN complication_type c ON c.complication_type_id = f.complication_type_id ")
# A completed surgery should have its first check within this time.
FIRST_CHECK_DAYS = 45
MISSING = (" FROM surgery s JOIN patient p ON p.patient_id = s.patient_id "
           "JOIN department d ON d.department_id = s.department_id "
           "WHERE s.status = 'COMPLETED' AND s.start_time < CURDATE() - INTERVAL ? DAY "
           "AND NOT EXISTS (SELECT 1 FROM follow_up f WHERE f.surgery_id = s.surgery_id)")


@bp.get("")
@require("followup.read")
def index():
    parts, params = ["1 = 1"], []
    severity, kind = request.args.get("severity", ""), request.args.get("complication", "")
    if severity in ("NONE",) + services.SEVERITY:
        parts.append("f.severity = ?")
        params.append(severity)
    if kind == "any":
        parts.append("f.complication_type_id IS NOT NULL")
    elif kind.isdigit():
        parts.append("f.complication_type_id = ?")
        params.append(int(kind))
    date_from, date_to = date_arg("from"), date_arg("to")
    if date_from:
        parts.append("f.visit_date >= ?")
        params.append(date_from)
    if date_to:
        parts.append("f.visit_date <= ?")
        params.append(date_to)
    search = request.args.get("q", "").strip()
    if search:
        parts.append("(p.mrn LIKE ? OR CONCAT(p.first_name, ' ', p.last_name) LIKE ? "
                     "OR s.procedure_name LIKE ?)")
        params += [like(search)] * 3
    condition = " WHERE " + " AND ".join(parts)
    sort, direction = sorting(COLUMNS, "visit_date", "desc")
    sql = ("SELECT f.follow_up_id AS id, f.surgery_id, "
           + ", ".join(f"{c[1]} AS {k}" for k, c in COLUMNS.items()) + SOURCE + condition
           + f" ORDER BY {COLUMNS[sort][1]} {direction}, f.follow_up_id")
    if request.args.get("format") == "csv":
        return csv_response("follow-ups", [(k, c[0]) for k, c in COLUMNS.items()],
                            db.query(sql, params))
    total = db.value("SELECT COUNT(*)" + SOURCE + condition, params)
    page = page_number()
    rows = db.query(sql + " LIMIT ? OFFSET ?", params + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
    return render_template(
        "followups/list.html", rows=rows, total=total, page=page, sort=sort, direction=direction,
        columns=COLUMNS, search=search, severity=severity, kind=kind, date_from=date_from,
        date_to=date_to, severities=("NONE",) + services.SEVERITY,
        complications=options("complication"),
        missing=db.value("SELECT COUNT(*)" + MISSING, (FIRST_CHECK_DAYS,)))


@bp.get("/missing")
@require("followup.read")
def missing():
    total = db.value("SELECT COUNT(*)" + MISSING, (FIRST_CHECK_DAYS,))
    page = page_number()
    rows = db.query(
        "SELECT s.surgery_id, s.start_time, s.procedure_name, d.code AS department, p.mrn, "
        "p.phone, CONCAT(p.first_name, ' ', p.last_name) AS patient, "
        "DATEDIFF(CURDATE(), s.start_time) AS days" + MISSING
        + " ORDER BY s.start_time LIMIT ? OFFSET ?",
        (FIRST_CHECK_DAYS, PAGE_SIZE, (page - 1) * PAGE_SIZE))
    return render_template("followups/missing.html", rows=rows, total=total, page=page,
                           days=FIRST_CHECK_DAYS)


@bp.route("/new/<int:surgery_id>", methods=["GET", "POST"])
@bp.route("/<int:follow_up_id>/edit", methods=["GET", "POST"])
@require("followup.write")
def edit(surgery_id=None, follow_up_id=None):
    row, item_ids = None, []
    if follow_up_id:
        row = db.one("SELECT * FROM follow_up WHERE follow_up_id = ?", (follow_up_id,))
        if row is None:
            abort(404)
        surgery_id = row["surgery_id"]
        item_ids = [r["item_id"] for r in db.query(
            "SELECT item_id FROM follow_up_item WHERE follow_up_id = ?", (follow_up_id,))]
    surgery = db.one("SELECT s.surgery_id, s.procedure_name, DATE(s.start_time) AS day, "
                     "CONCAT(p.first_name, ' ', p.last_name) AS patient, p.mrn FROM surgery s "
                     "JOIN patient p ON p.patient_id = s.patient_id WHERE s.surgery_id = ?",
                     (surgery_id,))
    if surgery is None:
        abort(404)
    if request.method == "POST":
        current = request.form
        try:
            item_ids = forms.ids("item_id")
            complication = forms.integer("complication_type_id", "Complication", False)
            data = {
                "surgery_id": surgery_id,
                "recorded_by": forms.integer("recorded_by", "Recorded by"),
                "visit_date": forms.day("visit_date", "Visit"),
                "complication_type_id": complication,
                "severity": forms.choice("severity", "Severity", services.SEVERITY)
                            if complication else "NONE",
                "revision_required": 1 if complication and request.form.get("revision_required")
                                     else 0,
                "notes": forms.text("notes", "Notes", False, 5000),
            }
            services.save_follow_up(data, item_ids, follow_up_id)
            flash("The follow-up was saved.", "success")
            return redirect(url_for("surgeries.detail", surgery_id=surgery_id))
        except RuleError as exc:
            flash(str(exc), "error")
    else:
        current = row or {"visit_date": date.today(), "recorded_by": g.user["staff_id"]}
    implants = db.query("SELECT item_id, serial_number, product_name, implant_site, status "
                        "FROM v_implant_item_state WHERE surgery_id = ? ORDER BY item_id",
                        (surgery_id,))
    return render_template("followups/form.html", row=row, current=current, surgery=surgery,
                           implants=implants, item_ids=item_ids, staff=options("staff"),
                           severities=services.SEVERITY, complications=options("complication"),
                           ), 422 if request.method == "POST" else 200
