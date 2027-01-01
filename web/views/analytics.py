"""Reports with GROUP BY and window functions, as charts, tables and CSV."""
from datetime import date, timedelta

from flask import Blueprint, abort, render_template, request

from .. import db
from ..entities import options
from ..security import require
from ..ui import csv_response, date_arg

bp = Blueprint("analytics", __name__, url_prefix="/analytics")

DAILY_WINDOW = 90


def scope():
    """Period and department chosen in the filter row."""
    today = date.today()
    start = date_arg("from", today.replace(day=1).replace(year=today.year - 1))
    end = date_arg("to", today)
    if start > end:
        start, end = end, start
    department = request.args.get("department", 0, type=int)
    return start, end, department


# In every report: ? = 0 OR department = ? switches the department filter off.

def daily(start, end, department):
    start = max(start, end - timedelta(days=DAILY_WINDOW - 1))
    return db.query(
        "WITH RECURSIVE days AS (SELECT CAST(? AS DATE) AS day UNION ALL "
        "SELECT day + INTERVAL 1 DAY FROM days WHERE day < ?), "
        "counts AS (SELECT DATE(start_time) AS day, COUNT(*) AS n FROM surgery "
        "WHERE status = 'COMPLETED' AND start_time >= ? AND start_time < ? + INTERVAL 1 DAY "
        "AND (? = 0 OR department_id = ?) GROUP BY DATE(start_time)) "
        "SELECT d.day, COALESCE(c.n, 0) AS surgeries, "
        "ROUND(AVG(COALESCE(c.n, 0)) OVER (ORDER BY d.day ROWS BETWEEN 6 PRECEDING "
        "AND CURRENT ROW), 2) AS average_7d, "
        "SUM(COALESCE(c.n, 0)) OVER (ORDER BY d.day) AS running_total "
        "FROM days d LEFT JOIN counts c ON c.day = d.day ORDER BY d.day",
        (start, end, start, end, department, department))


def monthly(start, end, department):
    """Whole months between the two dates, from the view with window functions."""
    return db.query(
        "SELECT CONCAT(yr, '-', LPAD(mon, 2, '0')) AS month, department_id, department_code, "
        "surgeries, implants, rank_in_month, surgeries_ytd, change_vs_prev_month "
        "FROM v_department_monthly_stats WHERE yr * 100 + mon BETWEEN ? AND ? "
        "AND (? = 0 OR department_id = ?) ORDER BY yr, mon, department_id",
        (start.year * 100 + start.month, end.year * 100 + end.month, department, department))


def annual(start, end, department):
    return db.query(
        "SELECT y.yr AS year, y.surgeries, y.implants, y.complications, "
        "ROUND(100 * y.complications / y.surgeries, 1) AS complication_pct, "
        "y.surgeries - LAG(y.surgeries) OVER (ORDER BY y.yr) AS change_vs_prev_year "
        "FROM (SELECT YEAR(s.start_time) AS yr, COUNT(*) AS surgeries, "
        "SUM((SELECT COUNT(*) FROM implant_item i WHERE i.surgery_id = s.surgery_id)) AS implants, "
        "SUM(EXISTS (SELECT 1 FROM follow_up f WHERE f.surgery_id = s.surgery_id "
        "AND f.complication_type_id IS NOT NULL)) AS complications "
        "FROM surgery s WHERE s.status = 'COMPLETED' AND (? = 0 OR s.department_id = ?) "
        "GROUP BY YEAR(s.start_time)) y ORDER BY y.yr", (department, department))


def rooms(start, end, department):
    return db.query(
        "SELECT u.room_code, SUM(u.surgeries) AS surgeries, COUNT(*) AS days_used, "
        "ROUND(SUM(u.booked_minutes) / 60, 1) AS booked_hours, "
        "ROUND(AVG(u.utilization_pct), 1) AS utilization, "
        "MAX(u.utilization_pct) AS busiest_day "
        "FROM v_or_utilization_daily u JOIN operating_room o ON o.or_id = u.or_id "
        "WHERE u.op_date BETWEEN ? AND ? AND (? = 0 OR o.department_id = ?) "
        "GROUP BY u.or_id, u.room_code ORDER BY utilization DESC",
        (start, end, department, department))


def usage(start, end, department):
    return db.query(
        "SELECT p.name AS product, v.name AS vendor, COUNT(*) AS implanted, "
        "RANK() OVER (ORDER BY COUNT(*) DESC) AS position, "
        "ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share "
        "FROM implant_item i JOIN surgery s ON s.surgery_id = i.surgery_id "
        "JOIN lot l ON l.lot_id = i.lot_id JOIN product p ON p.product_id = l.product_id "
        "JOIN vendor v ON v.vendor_id = p.vendor_id "
        "WHERE s.start_time >= ? AND s.start_time < ? + INTERVAL 1 DAY "
        "AND (? = 0 OR s.department_id = ?) GROUP BY p.product_id, p.name, v.name "
        "ORDER BY implanted DESC, product", (start, end, department, department))


def complications(*_scope):
    return db.query(
        "SELECT product_name AS product, vendor_name AS vendor, items_implanted, "
        "items_with_complication, complication_rate_pct FROM v_complication_rate_product "
        "ORDER BY complication_rate_pct DESC, items_implanted DESC")


def vendors(*_scope):
    return db.query(
        "SELECT vendor_name AS vendor, SUM(items_implanted) AS items_implanted, "
        "SUM(items_with_complication) AS items_with_complication, "
        "ROUND(100 * SUM(items_with_complication) / SUM(items_implanted), 2) "
        "AS complication_rate_pct FROM v_complication_rate_product "
        "GROUP BY vendor_id, vendor_name ORDER BY complication_rate_pct DESC")


# name -> (query, columns of the table and the CSV file)
REPORTS = {
    "daily": (daily, [("day", "Day"), ("surgeries", "Surgeries"),
                      ("average_7d", "7-day average"), ("running_total", "Running total")]),
    "monthly": (monthly, [("month", "Month"), ("department_code", "Department"),
                          ("surgeries", "Surgeries"), ("implants", "Implants"),
                          ("rank_in_month", "Rank in month"),
                          ("surgeries_ytd", "Year to date"),
                          ("change_vs_prev_month", "Change")]),
    "annual": (annual, [("year", "Year"), ("surgeries", "Surgeries"), ("implants", "Implants"),
                        ("complications", "Surgeries with complication"),
                        ("complication_pct", "Complication rate %"),
                        ("change_vs_prev_year", "Change in surgeries")]),
    "rooms": (rooms, [("room_code", "Room"), ("surgeries", "Surgeries"),
                      ("days_used", "Days used"), ("booked_hours", "Booked hours"),
                      ("utilization", "Average utilisation %"),
                      ("busiest_day", "Busiest day %")]),
    "usage": (usage, [("position", "Rank"), ("product", "Product"), ("vendor", "Vendor"),
                      ("implanted", "Implanted"), ("share", "Share %")]),
    "complications": (complications, [
        ("product", "Product"), ("vendor", "Vendor"), ("items_implanted", "Implanted"),
        ("items_with_complication", "With complication"), ("complication_rate_pct", "Rate %")]),
    "vendors": (vendors, [
        ("vendor", "Vendor"), ("items_implanted", "Implanted"),
        ("items_with_complication", "With complication"), ("complication_rate_pct", "Rate %")]),
}


@bp.get("")
@require("analytics.read")
def index():
    start, end, department = scope()
    data = {name: query(start, end, department) for name, (query, _) in REPORTS.items()}
    # Fixed order of departments, so a department keeps its colour under any filter.
    departments = db.query("SELECT department_id AS id, code, name FROM department "
                           "WHERE department_id IN (SELECT department_id FROM surgery) "
                           "ORDER BY department_id")
    totals = db.one(
        "SELECT COUNT(*) AS surgeries, COALESCE(SUM(n.items), 0) AS implants, "
        "COALESCE(SUM(EXISTS (SELECT 1 FROM follow_up f WHERE f.surgery_id = s.surgery_id "
        "AND f.complication_type_id IS NOT NULL)), 0) AS complications "
        "FROM surgery s LEFT JOIN (SELECT surgery_id, COUNT(*) AS items FROM implant_item "
        "GROUP BY surgery_id) n ON n.surgery_id = s.surgery_id "
        "WHERE s.status = 'COMPLETED' AND s.start_time >= ? "
        "AND s.start_time < ? + INTERVAL 1 DAY AND (? = 0 OR s.department_id = ?)",
        (start, end, department, department))
    return render_template("analytics.html", data=data, totals=totals, start=start, end=end,
                           department=department, departments=departments,
                           all_departments=options("department"), daily_window=DAILY_WINDOW,
                           columns={name: columns for name, (_, columns) in REPORTS.items()})


@bp.get("/<report>.csv")
@require("analytics.read")
def export(report):
    if report not in REPORTS:
        abort(404)
    query, columns = REPORTS[report]
    return csv_response(report, columns, query(*scope()))
