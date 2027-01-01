from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import db, forms, services
from ..db import RuleError
from ..entities import options
from ..security import require
from ..ui import PAGE_SIZE, csv_response, date_arg, like, page_number, sorting

bp = Blueprint("surgeries", __name__, url_prefix="/surgeries")

COLUMNS = {
    "start_time": ("Start", "s.start_time"),
    "patient": ("Patient", "CONCAT(p.last_name, ' ', p.first_name)"),
    "mrn": ("MRN", "p.mrn"),
    "procedure_name": ("Procedure", "s.procedure_name"),
    "department": ("Department", "d.code"),
    "room": ("Room", "o.room_code"),
    "surgeon": ("Lead surgeon", "CONCAT(st.first_name, ' ', st.last_name)"),
    "urgency": ("Urgency", "s.urgency"),
    "status": ("Status", "s.status"),
}
SOURCE = (" FROM surgery s JOIN patient p ON p.patient_id = s.patient_id "
          "JOIN department d ON d.department_id = s.department_id "
          "JOIN operating_room o ON o.or_id = s.or_id "
          "LEFT JOIN surgery_team t ON t.surgery_id = s.surgery_id "
          "AND t.team_role = 'LEAD_SURGEON' LEFT JOIN staff st ON st.staff_id = t.staff_id ")


@bp.get("")
@require("surgery.read")
def index():
    parts, params = ["1 = 1"], []
    args = {name: request.args.get(name, "") for name in ("status", "urgency", "department", "room")}
    if args["status"] in services.SURGERY_STATUS:
        parts.append("s.status = ?")
        params.append(args["status"])
    if args["urgency"] in services.URGENCY:
        parts.append("s.urgency = ?")
        params.append(args["urgency"])
    if args["department"].isdigit():
        parts.append("s.department_id = ?")
        params.append(int(args["department"]))
    if args["room"].isdigit():
        parts.append("s.or_id = ?")
        params.append(int(args["room"]))
    if request.args.get("mine") and g.user["staff_id"]:
        parts.append("EXISTS (SELECT 1 FROM surgery_team x WHERE x.surgery_id = s.surgery_id "
                     "AND x.staff_id = ?)")
        params.append(g.user["staff_id"])
    date_from, date_to = date_arg("from"), date_arg("to")
    if date_from:
        parts.append("s.start_time >= ?")
        params.append(date_from)
    if date_to:
        parts.append("s.start_time < ? + INTERVAL 1 DAY")
        params.append(date_to)
    search = request.args.get("q", "").strip()
    if search:
        parts.append("(p.mrn LIKE ? OR CONCAT(p.first_name, ' ', p.last_name) LIKE ? "
                     "OR s.procedure_name LIKE ? OR CONCAT(st.first_name, ' ', st.last_name) LIKE ?)")
        params += [like(search)] * 4
    condition = " WHERE " + " AND ".join(parts)
    sort, direction = sorting(COLUMNS, "start_time", "desc")
    sql = ("SELECT s.surgery_id AS id, " + ", ".join(f"{c[1]} AS {k}" for k, c in COLUMNS.items())
           + SOURCE + condition + f" ORDER BY {COLUMNS[sort][1]} {direction}, s.surgery_id")
    if request.args.get("format") == "csv":
        return csv_response("surgeries", [(k, c[0]) for k, c in COLUMNS.items()],
                            db.query(sql, params))
    total = db.value("SELECT COUNT(*)" + SOURCE + condition, params)
    page = page_number()
    rows = db.query(sql + " LIMIT ? OFFSET ?", params + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
    return render_template("surgeries/list.html", rows=rows, total=total, page=page, sort=sort,
                           direction=direction, columns=COLUMNS, search=search, args=args,
                           statuses=services.SURGERY_STATUS, urgencies=services.URGENCY,
                           departments=options("department"), rooms=options("room"),
                           date_from=date_from, date_to=date_to)


def load(surgery_id):
    row = db.one(
        "SELECT s.*, p.mrn, CONCAT(p.first_name, ' ', p.last_name) AS patient, p.date_of_birth, "
        "p.sex, d.name AS department, o.room_code FROM surgery s "
        "JOIN patient p ON p.patient_id = s.patient_id "
        "JOIN department d ON d.department_id = s.department_id "
        "JOIN operating_room o ON o.or_id = s.or_id WHERE s.surgery_id = ?", (surgery_id,))
    if row is None:
        abort(404)
    return row


def team_of(surgery_id):
    return db.query(
        "SELECT t.staff_id, t.team_role, CONCAT(s.first_name, ' ', s.last_name) AS name "
        "FROM surgery_team t JOIN staff s ON s.staff_id = t.staff_id WHERE t.surgery_id = ? "
        "ORDER BY t.team_role, s.last_name", (surgery_id,))


@bp.get("/<int:surgery_id>")
@require("surgery.read")
def detail(surgery_id):
    row = load(surgery_id)
    implants = db.query(
        "SELECT x.*, (SELECT COUNT(*) FROM recall_lot rl WHERE rl.lot_id = x.lot_id) AS recalls "
        "FROM v_implant_item_state x WHERE x.surgery_id = ? ORDER BY x.item_id", (surgery_id,))
    follow_ups = db.query(
        "SELECT f.*, c.name AS complication, CONCAT(s.first_name, ' ', s.last_name) AS recorder, "
        "(SELECT GROUP_CONCAT(i.serial_number ORDER BY i.serial_number SEPARATOR ', ') "
        "FROM follow_up_item fi JOIN implant_item i ON i.item_id = fi.item_id "
        "WHERE fi.follow_up_id = f.follow_up_id) AS serials "
        "FROM follow_up f JOIN staff s ON s.staff_id = f.recorded_by "
        "LEFT JOIN complication_type c ON c.complication_type_id = f.complication_type_id "
        "WHERE f.surgery_id = ? ORDER BY f.visit_date DESC, f.follow_up_id DESC", (surgery_id,))
    return render_template("surgeries/detail.html", row=row, team=team_of(surgery_id),
                           implants=implants, follow_ups=follow_ups,
                           can_implant=row["status"] in services.IMPLANTING)


def read_team():
    team = []
    for staff_id, role in zip(request.form.getlist("team_staff"), request.form.getlist("team_role")):
        if not staff_id:
            continue
        if not staff_id.isdigit() or role not in services.TEAM_ROLES:
            raise RuleError("The team is not valid.")
        team.append((int(staff_id), role))
    return team


def read_surgery():
    return {
        "patient_id": forms.integer("patient_id", "Patient"),
        "or_id": forms.integer("or_id", "Operating room"),
        "department_id": forms.integer("department_id", "Department"),
        "procedure_name": forms.text("procedure_name", "Procedure", maxlen=150),
        "procedure_code": forms.text("procedure_code", "Procedure code", False, 10),
        "urgency": forms.choice("urgency", "Urgency", services.URGENCY),
        "status": forms.choice("status", "Status", services.SURGERY_STATUS),
        "start_time": forms.moment("start_time", "Start"),
        "end_time": forms.moment("end_time", "End"),
        "notes": forms.text("notes", "Notes", False, 5000),
    }


@bp.route("/new", methods=["GET", "POST"])
@bp.route("/<int:surgery_id>/edit", methods=["GET", "POST"])
@require("surgery.write")
def edit(surgery_id=None):
    row = load(surgery_id) if surgery_id else None
    implants = []
    if request.method == "POST":
        current = request.form
        team = [{"staff_id": s, "team_role": r} for s, r in
                zip(request.form.getlist("team_staff"), request.form.getlist("team_role"))]
        pairs = [(i, s.strip()[:50]) for i, s in
                 zip(request.form.getlist("item_id"), request.form.getlist("item_site")) if i]
        try:
            data, members = read_surgery(), read_team()
            if surgery_id:
                services.update_surgery(surgery_id, data, members)
                flash("The surgery was saved.", "success")
            else:
                if not all(i.isdigit() for i, _ in pairs):
                    raise RuleError("A selected implant is not valid.")
                surgery_id = services.register_surgery(
                    data, members, [(int(i), s) for i, s in pairs])
                flash("The surgery was registered.", "success")
            return redirect(url_for("surgeries.detail", surgery_id=surgery_id))
        except RuleError as exc:
            flash(str(exc), "error")
        for item_id, site in pairs:
            if item_id.isdigit():
                item = db.one("SELECT CONCAT(serial_number, ' · ', product_name) AS text "
                              "FROM v_implant_item_state WHERE item_id = ?", (int(item_id),))
                if item:
                    implants.append({"id": item_id, "text": item["text"], "site": site})
    elif row:
        current, team = row, team_of(surgery_id)
    else:
        current = {"status": "SCHEDULED", "urgency": "ELECTIVE",
                   "patient_id": request.args.get("patient_id", type=int)}
        lead = g.user["staff_id"] or ""
        team = [{"staff_id": lead, "team_role": "LEAD_SURGEON"},
                {"staff_id": "", "team_role": "ANAESTHETIST"},
                {"staff_id": "", "team_role": "SCRUB_NURSE"}]
    patient_id = str(current.get("patient_id") or "")
    patient_text = db.value(
        "SELECT CONCAT(last_name, ' ', first_name, ' · ', mrn) FROM patient WHERE patient_id = ?",
        (int(patient_id),)) if patient_id.isdigit() else ""
    return render_template(
        "surgeries/form.html", row=row, current=current, team=team, implants=implants,
        patient_text=patient_text or "", departments=options("department"), rooms=options("room"),
        staff=options("staff"), roles=services.TEAM_ROLES, statuses=services.SURGERY_STATUS,
        urgencies=services.URGENCY), 422 if request.method == "POST" else 200


@bp.post("/<int:surgery_id>/implants")
@require("surgery.write")
def add_implant(surgery_id):
    load(surgery_id)
    try:
        services.add_implant(surgery_id, forms.integer("item_id", "Implant"),
                             forms.text("item_site", "Site", False, 50))
        flash("The implant was recorded.", "success")
    except RuleError as exc:
        flash(str(exc), "error")
    return redirect(url_for("surgeries.detail", surgery_id=surgery_id))


@bp.post("/<int:surgery_id>/implants/<int:item_id>/explant")
@require("surgery.write")
def explant(surgery_id, item_id):
    try:
        services.explant(surgery_id, item_id)
        flash("The implant was marked as explanted.", "success")
    except RuleError as exc:
        flash(str(exc), "error")
    return redirect(url_for("surgeries.detail", surgery_id=surgery_id))


@bp.post("/<int:surgery_id>/delete")
@require("surgery.delete")
def delete(surgery_id):
    load(surgery_id)
    try:
        with db.friendly_errors():
            db.execute("DELETE FROM surgery WHERE surgery_id = ?", (surgery_id,))
    except RuleError:
        flash("This surgery has implants or follow-ups, so it cannot be deleted. "
              "A surgery that did not take place can be cancelled.", "error")
        return redirect(url_for("surgeries.detail", surgery_id=surgery_id))
    flash("The surgery was deleted.", "success")
    return redirect(url_for("surgeries.index"))
