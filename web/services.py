"""Operations that touch several tables in one transaction.

These functions are the single place where the web interface writes surgeries,
implants, follow-ups and recalls. The rules checked here are the ones listed in
db/normalization.md for triggers. When the stored procedures register_surgery,
update_surgery and recall_impact exist, only the bodies below need to change.
"""
from . import db
from .db import RuleError

TEAM_ROLES = ("LEAD_SURGEON", "ASSISTANT_SURGEON", "ANAESTHETIST",
              "SCRUB_NURSE", "CIRCULATING_NURSE")
SURGERY_STATUS = ("SCHEDULED", "IN_PROGRESS", "COMPLETED", "CANCELLED")
URGENCY = ("ELECTIVE", "URGENT", "EMERGENCY")
SEVERITY = ("MILD", "MODERATE", "SEVERE", "LIFE_THREATENING")
SURGERY_FIELDS = ("patient_id", "or_id", "department_id", "procedure_name",
                  "procedure_code", "urgency", "status", "start_time", "end_time", "notes")
IMPLANTING = ("IN_PROGRESS", "COMPLETED")


def _check_schedule(data, team, surgery_id=0):
    """No overlap in the room or for a team member."""
    if data["end_time"] <= data["start_time"]:
        raise RuleError("The end must be after the start.")
    if data["status"] == "CANCELLED":
        return
    if data["status"] in IMPLANTING and db.value("SELECT ? > NOW()", (data["start_time"],)):
        raise RuleError("A surgery that starts in the future cannot be in progress or completed.")
    # Two bookings must not check at the same time. The lock is released when
    # the connection closes at the end of the request, after the commit.
    if not db.value("SELECT GET_LOCK('implant_tracking.schedule', 5)"):
        raise RuleError("Somebody else is booking right now. Please try again.")
    clash = db.one(
        "SELECT o.room_code, s.start_time, s.end_time FROM surgery s "
        "JOIN operating_room o ON o.or_id = s.or_id "
        "WHERE s.or_id = ? AND s.surgery_id <> ? AND s.status <> 'CANCELLED' "
        "AND s.start_time < ? AND s.end_time > ? LIMIT 1",
        (data["or_id"], surgery_id, data["end_time"], data["start_time"]))
    if clash:
        raise RuleError(f"{clash['room_code']} is already booked from "
                        f"{clash['start_time']:%Y-%m-%d %H:%M} to {clash['end_time']:%H:%M}.")
    for staff_id, _ in team:
        clash = db.one(
            "SELECT CONCAT(st.first_name, ' ', st.last_name) AS name, s.start_time, s.end_time "
            "FROM surgery_team t JOIN surgery s ON s.surgery_id = t.surgery_id "
            "JOIN staff st ON st.staff_id = t.staff_id "
            "WHERE t.staff_id = ? AND s.surgery_id <> ? AND s.status <> 'CANCELLED' "
            "AND s.start_time < ? AND s.end_time > ? LIMIT 1",
            (staff_id, surgery_id, data["end_time"], data["start_time"]))
        if clash:
            raise RuleError(f"{clash['name']} is already in another surgery from "
                            f"{clash['start_time']:%Y-%m-%d %H:%M} to {clash['end_time']:%H:%M}.")


def _check_team(team):
    if [role for _, role in team].count("LEAD_SURGEON") != 1:
        raise RuleError("The team needs exactly one lead surgeon.")
    if len({staff_id for staff_id, _ in team}) != len(team):
        raise RuleError("A staff member can be in the team only once.")
    for staff_id, role in team:
        person = db.one("SELECT staff_type, CONCAT(first_name, ' ', last_name) AS name "
                        "FROM staff WHERE staff_id = ?", (staff_id,))
        if person is None:
            raise RuleError("A selected staff member does not exist any more.")
        if role == "LEAD_SURGEON" and person["staff_type"] != "SURGEON":
            raise RuleError(f"{person['name']} is not a surgeon and cannot lead a surgery.")


def _save_team(surgery_id, team):
    for staff_id, role in team:
        db.execute("INSERT INTO surgery_team (surgery_id, staff_id, team_role) VALUES (?, ?, ?)",
                   (surgery_id, staff_id, role))


def _implant(surgery_id, item_id, site):
    item = db.one("SELECT item_id, lot_id, serial_number, status FROM implant_item "
                  "WHERE item_id = ? FOR UPDATE", (item_id,))
    if item is None:
        raise RuleError("A selected implant does not exist any more.")
    serial = item["serial_number"]
    if item["status"] != "IN_STOCK":
        raise RuleError(f"Implant {serial} is not in stock any more.")
    if db.one("SELECT 1 AS x FROM recall_lot WHERE lot_id = ? LIMIT 1", (item["lot_id"],)):
        raise RuleError(f"Implant {serial} is from a recalled lot and cannot be used.")
    dates = db.one("SELECT l.expiry_date, l.expiry_date <= DATE(s.start_time) AS expired, "
                   "l.received_date > DATE(s.start_time) AS too_early, l.received_date "
                   "FROM lot l JOIN surgery s ON s.surgery_id = ? WHERE l.lot_id = ?",
                   (surgery_id, item["lot_id"]))
    if dates["expired"]:
        raise RuleError(f"Implant {serial} expires on {dates['expiry_date']} and cannot be used.")
    if dates["too_early"]:
        raise RuleError(f"Implant {serial} only arrived on {dates['received_date']}, "
                        "after the surgery date.")
    db.execute("UPDATE implant_item SET status = 'IMPLANTED', surgery_id = ?, implant_site = ? "
               "WHERE item_id = ?", (surgery_id, site or None, item_id))


def register_surgery(data, team, implants=()):
    """team: [(staff_id, role)], implants: [(item_id, site)]. Returns the new id."""
    if implants and data["status"] not in IMPLANTING:
        raise RuleError("Implants can only be recorded for a surgery in progress or completed.")
    with db.friendly_errors(), db.transaction():
        _check_team(team)
        _check_schedule(data, team)
        surgery_id, _ = db.execute(
            f"INSERT INTO surgery ({', '.join(SURGERY_FIELDS)}) "
            f"VALUES ({', '.join('?' * len(SURGERY_FIELDS))})",
            [data[f] for f in SURGERY_FIELDS])
        _save_team(surgery_id, team)
        for item_id, site in implants:
            _implant(surgery_id, item_id, site)
        return surgery_id


def update_surgery(surgery_id, data, team):
    with db.friendly_errors(), db.transaction():
        if not db.one("SELECT surgery_id FROM surgery WHERE surgery_id = ? FOR UPDATE",
                      (surgery_id,)):
            raise RuleError("This surgery does not exist any more.")
        _check_team(team)
        _check_schedule(data, team, surgery_id)
        if data["status"] not in IMPLANTING and db.one(
                "SELECT 1 AS x FROM implant_item WHERE surgery_id = ? LIMIT 1", (surgery_id,)):
            raise RuleError("This surgery has implants, so it must stay in progress or completed.")
        late = db.one(
            "SELECT i.serial_number FROM implant_item i JOIN lot l ON l.lot_id = i.lot_id "
            "WHERE i.surgery_id = ? AND (l.expiry_date <= DATE(?) OR l.received_date > DATE(?)) "
            "LIMIT 1", (surgery_id, data["start_time"], data["start_time"]))
        if late:
            raise RuleError(f"On this date implant {late['serial_number']} was expired "
                            "or not yet received.")
        if db.one("SELECT 1 AS x FROM follow_up WHERE surgery_id = ? AND visit_date < DATE(?) "
                  "LIMIT 1", (surgery_id, data["start_time"])):
            raise RuleError("There is a follow-up before this date.")
        db.execute(f"UPDATE surgery SET {', '.join(f + ' = ?' for f in SURGERY_FIELDS)} "
                   "WHERE surgery_id = ?", [data[f] for f in SURGERY_FIELDS] + [surgery_id])
        db.execute("DELETE FROM surgery_team WHERE surgery_id = ?", (surgery_id,))
        _save_team(surgery_id, team)


def add_implant(surgery_id, item_id, site):
    with db.friendly_errors(), db.transaction():
        status = db.value("SELECT status FROM surgery WHERE surgery_id = ? FOR UPDATE",
                          (surgery_id,))
        if status not in IMPLANTING:
            raise RuleError("Implants can only be recorded for a surgery in progress or completed.")
        _implant(surgery_id, item_id, site)


def explant(surgery_id, item_id):
    with db.friendly_errors():
        _, changed = db.execute(
            "UPDATE implant_item SET status = 'EXPLANTED' "
            "WHERE item_id = ? AND surgery_id = ? AND status = 'IMPLANTED'", (item_id, surgery_id))
    if not changed:
        raise RuleError("Only an implanted item can be marked as explanted.")


def save_follow_up(data, item_ids, follow_up_id=None):
    fields = ("surgery_id", "recorded_by", "visit_date", "complication_type_id",
              "severity", "revision_required", "notes")
    with db.friendly_errors(), db.transaction():
        surgery = db.one("SELECT status, DATE(start_time) AS day FROM surgery "
                         "WHERE surgery_id = ? FOR UPDATE", (data["surgery_id"],))
        if surgery is None or surgery["status"] != "COMPLETED":
            raise RuleError("A follow-up needs a completed surgery.")
        if data["visit_date"] < surgery["day"]:
            raise RuleError(f"The visit cannot be before the surgery on {surgery['day']}.")
        if db.value("SELECT ? > CURDATE()", (data["visit_date"],)):
            raise RuleError("The visit cannot be in the future.")
        if follow_up_id:
            db.execute(f"UPDATE follow_up SET {', '.join(f + ' = ?' for f in fields)} "
                       "WHERE follow_up_id = ?", [data[f] for f in fields] + [follow_up_id])
            db.execute("DELETE FROM follow_up_item WHERE follow_up_id = ?", (follow_up_id,))
        else:
            follow_up_id, _ = db.execute(
                f"INSERT INTO follow_up ({', '.join(fields)}) "
                f"VALUES ({', '.join('?' * len(fields))})", [data[f] for f in fields])
        for item_id in item_ids:
            db.execute("INSERT INTO follow_up_item (follow_up_id, item_id) VALUES (?, ?)",
                       (follow_up_id, item_id))
        return follow_up_id


def save_recall(data, lot_ids, recall_id=None):
    fields = ("vendor_id", "reference_no", "title", "reason", "recall_class",
              "issued_date", "closed_date")
    if not lot_ids:
        raise RuleError("Select at least one affected lot.")
    with db.friendly_errors(), db.transaction():
        for lot_id in lot_ids:
            vendor = db.value("SELECT p.vendor_id FROM lot l JOIN product p "
                              "ON p.product_id = l.product_id WHERE l.lot_id = ?", (lot_id,))
            if vendor != data["vendor_id"]:
                raise RuleError("Every lot must belong to a product of the recalling vendor.")
        if recall_id:
            db.execute(f"UPDATE recall SET {', '.join(f + ' = ?' for f in fields)} "
                       "WHERE recall_id = ?", [data[f] for f in fields] + [recall_id])
            db.execute("DELETE FROM recall_lot WHERE recall_id = ?", (recall_id,))
        else:
            recall_id, _ = db.execute(
                f"INSERT INTO recall ({', '.join(fields)}) "
                f"VALUES ({', '.join('?' * len(fields))})", [data[f] for f in fields])
        for lot_id in lot_ids:
            db.execute("INSERT INTO recall_lot (recall_id, lot_id) VALUES (?, ?)",
                       (recall_id, lot_id))
        return recall_id


def recall_impact(recall_id):
    """Every implanted item of the recalled lots with patient, surgeon and follow-up."""
    return db.query("SELECT * FROM v_recall_impact WHERE recall_id = ? "
                    "ORDER BY surgery_date DESC, item_id", (recall_id,))


def quarantine_recalled(recall_id):
    with db.friendly_errors():
        _, changed = db.execute(
            "UPDATE implant_item SET status = 'QUARANTINED' WHERE status = 'IN_STOCK' "
            "AND lot_id IN (SELECT lot_id FROM recall_lot WHERE recall_id = ?)", (recall_id,))
    return changed


def receive_items(lot_id, serials):
    """Add several items of one lot to stock. All of them or none."""
    with db.friendly_errors(), db.transaction():
        recalled = db.one("SELECT 1 AS x FROM recall_lot WHERE lot_id = ? LIMIT 1", (lot_id,))
        status = "QUARANTINED" if recalled else "IN_STOCK"
        for serial in serials:
            db.execute("INSERT INTO implant_item (lot_id, serial_number, status) "
                       "VALUES (?, ?, ?)", (lot_id, serial, status))
    return status


# Items without a surgery may move between these states.
STOCK_MOVES = {
    "QUARANTINED": ("IN_STOCK",),
    "IN_STOCK": ("QUARANTINED",),
    "DISCARDED": ("IN_STOCK", "QUARANTINED"),
}


def move_item(item_id, new_status):
    sources = STOCK_MOVES.get(new_status)
    if not sources:
        raise RuleError("This status cannot be set here.")
    with db.friendly_errors(), db.transaction():
        item = db.one("SELECT status, lot_id, serial_number FROM implant_item "
                      "WHERE item_id = ? FOR UPDATE", (item_id,))
        if item is None or item["status"] not in sources:
            raise RuleError("The item has changed in the meantime. Please check its status.")
        if new_status == "IN_STOCK" and db.one(
                "SELECT 1 AS x FROM recall_lot rl JOIN recall r ON r.recall_id = rl.recall_id "
                "WHERE rl.lot_id = ? AND r.closed_date IS NULL LIMIT 1", (item["lot_id"],)):
            raise RuleError("The lot is in an open recall, so the item must stay in quarantine.")
        db.execute("UPDATE implant_item SET status = ? WHERE item_id = ?", (new_status, item_id))
        return item["serial_number"]
