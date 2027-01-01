"""JSON search used by the type-ahead fields (lists too long for a dropdown)."""
from flask import Blueprint, abort, jsonify, request

from .. import db
from ..security import check
from ..ui import like

bp = Blueprint("lookups", __name__)

LOOKUPS = {
    "patients": ("surgery.read",
                 "SELECT patient_id AS id, CONCAT(last_name, ' ', first_name, ' · ', mrn) AS text, "
                 "date_of_birth AS hint FROM patient "
                 "WHERE mrn LIKE ? OR CONCAT(last_name, ' ', first_name, ' ', last_name) LIKE ? "
                 "ORDER BY last_name, first_name LIMIT 20", 2),
    "lots": ("catalog.read",
             "SELECT l.lot_id AS id, CONCAT(l.lot_number, ' · ', p.name) AS text, "
             "CONCAT('expires ', l.expiry_date) AS hint FROM lot l "
             "JOIN product p ON p.product_id = l.product_id "
             "WHERE (l.lot_number LIKE ? OR p.name LIKE ?) AND (? = 0 OR p.vendor_id = ?) "
             "ORDER BY l.received_date DESC LIMIT 20", 2),
    # Only items that may be implanted today.
    "usable-items": ("surgery.write",
                     "SELECT item_id AS id, CONCAT(serial_number, ' · ', product_name) AS text, "
                     "CONCAT('lot ', lot_number, ', expires ', expiry_date) AS hint "
                     "FROM v_implant_item_state WHERE status = 'IN_STOCK' "
                     "AND NOT is_recalled AND NOT is_expired "
                     "AND (serial_number LIKE ? OR lot_number LIKE ? OR product_name LIKE ?) "
                     "ORDER BY expiry_date LIMIT 20", 3),
}


@bp.get("/lookup/<name>")
def search(name):
    if name not in LOOKUPS:
        abort(404)
    permission, sql, count = LOOKUPS[name]
    check(permission)
    params = [like(request.args.get("q", "").strip())] * count
    if name == "lots":
        vendor = request.args.get("vendor", 0, type=int)
        params += [vendor, vendor]
    return jsonify([{"id": r["id"], "text": r["text"], "hint": str(r["hint"])}
                    for r in db.query(sql, params)])
