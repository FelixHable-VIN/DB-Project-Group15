from flask import Blueprint, render_template

from .. import db
from ..security import can

bp = Blueprint("dashboard", __name__)


@bp.get("/")
def index():
    data = {}
    data["recalls"] = db.query(
        "SELECT r.recall_id, r.reference_no, r.title, r.recall_class, r.issued_date, "
        "v.name AS vendor FROM recall r JOIN vendor v ON v.vendor_id = r.vendor_id "
        "WHERE r.closed_date IS NULL ORDER BY r.recall_class, r.issued_date DESC")
    if can("recall.patients"):
        rows = db.query(
            "SELECT recall_id, COUNT(DISTINCT patient_id) AS patients, "
            "COUNT(DISTINCT CASE WHEN last_follow_up IS NULL OR last_follow_up < issued_date "
            "THEN patient_id END) AS waiting FROM v_recall_impact "
            "WHERE recall_status = 'OPEN' GROUP BY recall_id")
        data["impact"] = {r["recall_id"]: r for r in rows}
    data["stock"] = db.one(
        "SELECT COALESCE(SUM(usability = 'USABLE'), 0) AS usable, "
        "COALESCE(SUM(usability = 'QUARANTINED'), 0) AS quarantined, "
        "COALESCE(SUM(usability LIKE 'BLOCKED%'), 0) AS blocked FROM v_implant_item_state")
    data["expiring"] = db.query("SELECT * FROM v_stock_expiring_90d ORDER BY expiry_date LIMIT 6")
    data["expiring_items"] = db.value(
        "SELECT COALESCE(SUM(items_in_stock), 0) FROM v_stock_expiring_90d")
    if can("analytics.read"):
        data["surgeries"] = db.one(
            "SELECT COALESCE(SUM(start_time >= DATE_FORMAT(CURDATE(), '%Y-%m-01')), 0) AS this_month, "
            "COALESCE(SUM(start_time < DATE_FORMAT(CURDATE(), '%Y-%m-01')), 0) AS last_month "
            "FROM surgery WHERE status = 'COMPLETED' "
            "AND start_time >= DATE_FORMAT(CURDATE(), '%Y-%m-01') - INTERVAL 1 MONTH "
            "AND start_time < DATE_FORMAT(CURDATE(), '%Y-%m-01') + INTERVAL 1 MONTH")
        data["months"] = db.query(
            "SELECT DATE_FORMAT(start_time, '%Y-%m') AS month, COUNT(*) AS surgeries "
            "FROM surgery WHERE status = 'COMPLETED' "
            "AND start_time >= DATE_FORMAT(CURDATE(), '%Y-%m-01') - INTERVAL 11 MONTH "
            "GROUP BY month ORDER BY month")
    if can("surgery.read"):
        data["upcoming"] = db.query(
            "SELECT s.surgery_id, s.start_time, s.procedure_name, s.urgency, o.room_code, "
            "CONCAT(p.first_name, ' ', p.last_name) AS patient "
            "FROM surgery s JOIN operating_room o ON o.or_id = s.or_id "
            "JOIN patient p ON p.patient_id = s.patient_id "
            "WHERE s.status = 'SCHEDULED' AND s.start_time >= CURDATE() "
            "ORDER BY s.start_time LIMIT 6")
    return render_template("dashboard.html", **data)
