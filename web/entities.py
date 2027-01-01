"""Description of the master data tables.

views/crud.py builds the list, search, filter, sort, form and delete pages of
every entity from these descriptions. Table and column names in SQL come only
from this file; values from the user are always bound as parameters.
"""
import secrets
from dataclasses import dataclass, field
from datetime import date

from flask import current_app, g

from . import db
from .db import RuleError


@dataclass
class Field:
    name: str
    label: str
    type: str = "text"            # text, email, date, number, bool, enum, ref, password
    required: bool = True
    choices: tuple = ()
    ref: str = ""                 # key of REFS, for type "ref"
    maxlen: int = 0
    pattern: str = ""
    help: str = ""
    filter: bool = False
    default: object = None
    on_create_only: bool = False


@dataclass
class Column:
    key: str
    label: str
    sql: str
    kind: str = "text"            # text, status, label, bool, number
    link: str = ""                # entity slug; the row must also have <key>_id
    link_sql: str = ""


@dataclass
class Related:
    title: str
    permission: str
    sql: str
    columns: tuple                # (key, label, kind)
    endpoint: str = ""            # detail page of each row, which returns "id"
    slug: str = ""


@dataclass
class Entity:
    slug: str
    table: str
    pk: str
    singular: str
    plural: str
    icon: str
    permission: str               # prefix, for example "catalog"
    title_sql: str
    fields: list
    columns: list
    source: str
    search: tuple
    sort: str
    direction: str = "asc"
    related: list = field(default_factory=list)
    prepare: object = None        # hook(values, row_id): check and complete values
    locked: object = None         # hook(row): reason why the row cannot be edited
    note: str = ""


# Dropdown lists for foreign keys that stay short.
REFS = {
    "department": "SELECT department_id AS id, CONCAT(name, ' (', code, ')') AS text "
                  "FROM department ORDER BY name",
    "staff": "SELECT s.staff_id AS id, CONCAT(s.last_name, ' ', s.first_name, ' · ', "
             "LOWER(s.staff_type), ' · ', d.code, IF(s.is_active, '', ' · inactive')) AS text "
             "FROM staff s JOIN department d ON d.department_id = s.department_id "
             "ORDER BY s.is_active DESC, s.last_name, s.first_name",
    "vendor": "SELECT vendor_id AS id, name AS text FROM vendor ORDER BY name",
    "product": "SELECT p.product_id AS id, CONCAT(p.name, ' · ', v.name) AS text "
               "FROM product p JOIN vendor v ON v.vendor_id = p.vendor_id ORDER BY p.name",
    "room": "SELECT or_id AS id, CONCAT(room_code, IF(is_active, '', ' (inactive)')) AS text "
            "FROM operating_room ORDER BY room_code",
    "complication": "SELECT complication_type_id AS id, name AS text "
                    "FROM complication_type ORDER BY name",
}


def options(ref):
    return db.query(REFS[ref])


# ---------------------------------------------------------------- hooks

def prepare_staff(values, row_id):
    if row_id and values.get("supervisor_id") == row_id:
        raise RuleError("A staff member cannot supervise themselves.")
    # Walk up the chain so that two people never supervise each other.
    boss, seen = values.get("supervisor_id"), set()
    while row_id and boss and boss not in seen:
        seen.add(boss)
        boss = db.value("SELECT supervisor_id FROM staff WHERE staff_id = ?", (boss,))
        if boss == row_id:
            raise RuleError("This supervisor already reports to this staff member.")


def prepare_patient(values, row_id):
    if values["date_of_birth"] > date.today():
        raise RuleError("The date of birth cannot be in the future.")
    national_id = values.pop("national_id", None)
    if not national_id:
        if not row_id:
            raise RuleError("The national ID is required.")
        return
    db.set_encryption_key()
    iv = secrets.token_bytes(16)
    values["national_id_enc"] = ("AES_ENCRYPT(?, @aes_key, ?)", (national_id, iv))
    values["national_id_iv"] = iv
    values["national_id_hash"] = (
        "UNHEX(SHA2(CONCAT(?, ?), 256))", (current_app.config["NID_PEPPER"], national_id))


def prepare_item(values, row_id):
    if values["status"] == "IN_STOCK" and db.one(
            "SELECT 1 AS x FROM recall_lot rl JOIN recall r ON r.recall_id = rl.recall_id "
            "WHERE rl.lot_id = ? AND r.closed_date IS NULL LIMIT 1", (values["lot_id"],)):
        raise RuleError("The lot is in an open recall, so the item must be quarantined.")


def prepare_user(values, row_id):
    password = values.pop("password", None)
    if password:
        if len(password) < 8:
            raise RuleError("The password needs at least 8 characters.")
        salt = secrets.token_hex(16)
        values["password_salt"] = salt
        values["password_hash"] = ("SHA2(CONCAT(?, ?), 256)", (salt, password))
    elif not row_id:
        raise RuleError("A new account needs a password.")
    if row_id == g.user["user_id"] and (not values["is_active"] or values["app_role"] != "admin"):
        raise RuleError("You cannot deactivate your own account or change your own role.")


def item_locked(row):
    if row["surgery_id"]:
        return "This item belongs to a surgery. Its record is changed from the surgery page."
    return None


# ---------------------------------------------------------------- tables

STAFF_TYPES = ("SURGEON", "ASSISTANT", "ANAESTHETIST", "NURSE")
CATEGORIES = ("HIP", "KNEE", "SPINE", "TRAUMA", "CARDIAC", "VASCULAR", "OTHER")

SURGERY_LIST = (
    "SELECT s.surgery_id AS id, s.start_time, s.procedure_name, o.room_code, s.status "
    "FROM surgery s JOIN operating_room o ON o.or_id = s.or_id ")
SURGERY_COLUMNS = (("start_time", "Start", "text"), ("procedure_name", "Procedure", "text"),
                   ("room_code", "Room", "text"), ("status", "Status", "status"))

ENTITIES = {e.slug: e for e in [
    Entity(
        "patients", "patient", "patient_id", "patient", "Patients", "person-vcard", "patient",
        "CONCAT(t.first_name, ' ', t.last_name, ' (', t.mrn, ')')",
        [Field("mrn", "MRN", maxlen=10, pattern="MRN[0-9]{7}", help="MRN followed by 7 digits"),
         Field("national_id", "National ID", maxlen=12, required=False, pattern="[0-9]{12}",
               help="12 digits. Stored encrypted. When editing, leave empty to keep it."),
         Field("first_name", "First name", maxlen=50),
         Field("last_name", "Last name", maxlen=50),
         Field("date_of_birth", "Date of birth", "date"),
         Field("sex", "Sex", "enum", choices=("F", "M", "X"), filter=True),
         Field("phone", "Phone", required=False, maxlen=20),
         Field("address", "Address", required=False, maxlen=200)],
        [Column("mrn", "MRN", "t.mrn"),
         Column("last_name", "Last name", "t.last_name"),
         Column("first_name", "First name", "t.first_name"),
         Column("date_of_birth", "Date of birth", "t.date_of_birth"),
         Column("sex", "Sex", "t.sex"),
         Column("phone", "Phone", "t.phone"),
         Column("surgeries", "Surgeries",
                "(SELECT COUNT(*) FROM surgery s WHERE s.patient_id = t.patient_id)", "number")],
        "patient t", ("t.mrn", "t.last_name", "t.first_name", "t.phone",
                      "CONCAT(t.first_name, ' ', t.last_name)"), "last_name",
        prepare=prepare_patient,
        note="A search for a full national ID finds the patient without decrypting any record.",
        related=[
            Related("Surgeries", "surgery.read",
                    SURGERY_LIST + "WHERE s.patient_id = ? ORDER BY s.start_time DESC",
                    SURGERY_COLUMNS, "surgeries.detail"),
            Related("Implants", "surgery.read",
                    "SELECT i.surgery_id AS id, p.name, i.serial_number, l.lot_number, "
                    "i.implant_site, i.status FROM implant_item i "
                    "JOIN surgery s ON s.surgery_id = i.surgery_id "
                    "JOIN lot l ON l.lot_id = i.lot_id "
                    "JOIN product p ON p.product_id = l.product_id "
                    "WHERE s.patient_id = ? ORDER BY s.start_time DESC",
                    (("name", "Product", "text"), ("serial_number", "Serial no.", "text"),
                     ("lot_number", "Lot", "text"), ("implant_site", "Site", "text"),
                     ("status", "Status", "status")), "surgeries.detail"),
            Related("Follow-ups", "followup.read",
                    "SELECT f.surgery_id AS id, f.visit_date, c.name AS complication, f.severity, "
                    "f.revision_required FROM follow_up f "
                    "JOIN surgery s ON s.surgery_id = f.surgery_id "
                    "LEFT JOIN complication_type c "
                    "ON c.complication_type_id = f.complication_type_id "
                    "WHERE s.patient_id = ? ORDER BY f.visit_date DESC",
                    (("visit_date", "Visit", "text"), ("complication", "Complication", "text"),
                     ("severity", "Severity", "status"),
                     ("revision_required", "Revision", "bool")), "surgeries.detail")]),
    Entity(
        "staff", "staff", "staff_id", "staff member", "Staff", "people", "master",
        "CONCAT(t.first_name, ' ', t.last_name)",
        [Field("first_name", "First name", maxlen=50),
         Field("last_name", "Last name", maxlen=50),
         Field("staff_type", "Type", "enum", choices=STAFF_TYPES, filter=True),
         Field("department_id", "Department", "ref", ref="department", filter=True),
         Field("supervisor_id", "Supervisor", "ref", ref="staff", required=False),
         Field("license_no", "Licence number", maxlen=20),
         Field("email", "E-mail", "email", maxlen=100),
         Field("phone", "Phone", required=False, maxlen=20),
         Field("hire_date", "Hired on", "date"),
         Field("is_active", "Active", "bool", filter=True, default=True)],
        [Column("last_name", "Last name", "t.last_name"),
         Column("first_name", "First name", "t.first_name"),
         Column("staff_type", "Type", "t.staff_type", "label"),
         Column("department", "Department", "d.name", link="departments",
                link_sql="t.department_id"),
         Column("supervisor", "Supervisor", "CONCAT(b.first_name, ' ', b.last_name)",
                link="staff", link_sql="t.supervisor_id"),
         Column("license_no", "Licence", "t.license_no"),
         Column("is_active", "Active", "t.is_active", "bool")],
        "staff t JOIN department d ON d.department_id = t.department_id "
        "LEFT JOIN staff b ON b.staff_id = t.supervisor_id",
        ("t.last_name", "t.first_name", "t.license_no", "t.email",
         "CONCAT(t.first_name, ' ', t.last_name)"), "last_name", prepare=prepare_staff,
        related=[Related("Recent surgeries", "surgery.read",
                         SURGERY_LIST + "JOIN surgery_team x ON x.surgery_id = s.surgery_id "
                         "WHERE x.staff_id = ? ORDER BY s.start_time DESC LIMIT 20",
                         SURGERY_COLUMNS, "surgeries.detail")]),
    Entity(
        "departments", "department", "department_id", "department", "Departments",
        "building", "master", "t.name",
        [Field("code", "Code", maxlen=10, pattern="[A-Z]{2,10}", help="2 to 10 capital letters"),
         Field("name", "Name", maxlen=100),
         Field("building", "Building", required=False, maxlen=50),
         Field("phone_ext", "Phone extension", required=False, maxlen=10)],
        [Column("code", "Code", "t.code"), Column("name", "Name", "t.name"),
         Column("building", "Building", "t.building"),
         Column("phone_ext", "Extension", "t.phone_ext"),
         Column("staff", "Active staff", "(SELECT COUNT(*) FROM staff s WHERE "
                "s.department_id = t.department_id AND s.is_active)", "number")],
        "department t", ("t.code", "t.name", "t.building"), "name",
        related=[Related("Staff", "master.read",
                         "SELECT staff_id AS id, CONCAT(first_name, ' ', last_name) AS name, "
                         "staff_type, is_active FROM staff WHERE department_id = ? "
                         "ORDER BY last_name",
                         (("name", "Name", "text"), ("staff_type", "Type", "label"),
                          ("is_active", "Active", "bool")), "crud.detail", "staff")]),
    Entity(
        "rooms", "operating_room", "or_id", "operating room", "Operating rooms",
        "door-open", "master", "t.room_code",
        [Field("room_code", "Room code", maxlen=10),
         Field("department_id", "Department", "ref", ref="department", required=False,
               filter=True, help="Leave empty for a shared room"),
         Field("floor_no", "Floor", "number"),
         Field("is_hybrid", "Hybrid room (imaging)", "bool", filter=True, default=False),
         Field("is_active", "Active", "bool", filter=True, default=True)],
        [Column("room_code", "Room", "t.room_code"),
         Column("department", "Department", "COALESCE(d.name, 'Shared')"),
         Column("floor_no", "Floor", "t.floor_no", "number"),
         Column("is_hybrid", "Hybrid", "t.is_hybrid", "bool"),
         Column("is_active", "Active", "t.is_active", "bool")],
        "operating_room t LEFT JOIN department d ON d.department_id = t.department_id",
        ("t.room_code", "d.name"), "room_code",
        related=[Related("Next and recent surgeries", "surgery.read",
                         SURGERY_LIST + "WHERE s.or_id = ? ORDER BY s.start_time DESC LIMIT 20",
                         SURGERY_COLUMNS, "surgeries.detail")]),
    Entity(
        "vendors", "vendor", "vendor_id", "vendor", "Vendors", "truck", "catalog", "t.name",
        [Field("name", "Name", maxlen=100),
         Field("country", "Country", maxlen=2, pattern="[A-Z]{2}", help="Two letters, e.g. DE"),
         Field("contact_email", "Contact e-mail", "email", required=False, maxlen=100),
         Field("phone", "Phone", required=False, maxlen=20)],
        [Column("name", "Name", "t.name"), Column("country", "Country", "t.country"),
         Column("contact_email", "Contact", "t.contact_email"),
         Column("phone", "Phone", "t.phone"),
         Column("products", "Products",
                "(SELECT COUNT(*) FROM product p WHERE p.vendor_id = t.vendor_id)", "number")],
        "vendor t", ("t.name", "t.country", "t.contact_email"), "name",
        related=[
            Related("Products", "catalog.read",
                    "SELECT product_id AS id, catalog_no, name, category FROM product "
                    "WHERE vendor_id = ? ORDER BY name",
                    (("catalog_no", "Catalogue no.", "text"), ("name", "Name", "text"),
                     ("category", "Category", "label")), "crud.detail", "products"),
            Related("Recalls", "recall.read",
                    "SELECT recall_id AS id, reference_no, title, issued_date, "
                    "IF(closed_date IS NULL, 'OPEN', 'CLOSED') AS state FROM recall "
                    "WHERE vendor_id = ? ORDER BY issued_date DESC",
                    (("reference_no", "Reference", "text"), ("title", "Title", "text"),
                     ("issued_date", "Issued", "text"), ("state", "Status", "status")),
                    "recalls.detail")]),
    Entity(
        "products", "product", "product_id", "product", "Products", "bandaid", "catalog",
        "t.name",
        [Field("name", "Name", maxlen=150),
         Field("vendor_id", "Vendor", "ref", ref="vendor", filter=True),
         Field("catalog_no", "Catalogue number", maxlen=30),
         Field("gtin", "GTIN", required=False, maxlen=14, pattern="[0-9]{14}", help="14 digits"),
         Field("category", "Category", "enum", choices=CATEGORIES, filter=True),
         Field("risk_class", "Risk class (EU MDR)", "enum", choices=("I", "IIa", "IIb", "III"),
               filter=True)],
        [Column("catalog_no", "Catalogue no.", "t.catalog_no"), Column("name", "Name", "t.name"),
         Column("vendor", "Vendor", "v.name", link="vendors", link_sql="t.vendor_id"),
         Column("category", "Category", "t.category", "label"),
         Column("risk_class", "Risk class", "t.risk_class"),
         Column("in_stock", "In stock", "(SELECT COUNT(*) FROM implant_item i JOIN lot l "
                "ON l.lot_id = i.lot_id WHERE l.product_id = t.product_id "
                "AND i.status = 'IN_STOCK')", "number")],
        "product t JOIN vendor v ON v.vendor_id = t.vendor_id",
        ("t.name", "t.catalog_no", "t.gtin", "v.name"), "name",
        related=[Related("Lots", "catalog.read",
                         "SELECT l.lot_id AS id, l.lot_number, l.received_date, l.expiry_date, "
                         "COUNT(i.item_id) AS items, COALESCE(SUM(i.status = 'IN_STOCK'), 0) "
                         "AS in_stock FROM lot l LEFT JOIN implant_item i ON i.lot_id = l.lot_id "
                         "WHERE l.product_id = ? GROUP BY l.lot_id ORDER BY l.expiry_date DESC",
                         (("lot_number", "Lot", "text"), ("received_date", "Received", "text"),
                          ("expiry_date", "Expires", "text"), ("items", "Items", "number"),
                          ("in_stock", "In stock", "number")), "crud.detail", "lots")]),
    Entity(
        "lots", "lot", "lot_id", "lot", "Lots", "boxes", "catalog",
        "CONCAT('Lot ', t.lot_number)",
        [Field("product_id", "Product", "ref", ref="product", filter=True),
         Field("lot_number", "Lot number", maxlen=30),
         Field("manufacture_date", "Manufactured on", "date"),
         Field("expiry_date", "Expires on", "date"),
         Field("received_date", "Received on", "date")],
        [Column("lot_number", "Lot", "t.lot_number"),
         Column("product", "Product", "p.name", link="products", link_sql="t.product_id"),
         Column("received_date", "Received", "t.received_date"),
         Column("expiry_date", "Expires", "t.expiry_date"),
         Column("items", "Items",
                "(SELECT COUNT(*) FROM implant_item i WHERE i.lot_id = t.lot_id)", "number"),
         Column("recalled", "Recalled",
                "EXISTS (SELECT 1 FROM recall_lot rl WHERE rl.lot_id = t.lot_id)", "bool")],
        "lot t JOIN product p ON p.product_id = t.product_id",
        ("t.lot_number", "p.name", "p.catalog_no"), "expiry_date",
        related=[
            Related("Implant items", "stock.read",
                    "SELECT item_id AS id, serial_number, usability AS state "
                    "FROM v_implant_item_state WHERE lot_id = ? ORDER BY serial_number",
                    (("serial_number", "Serial no.", "text"), ("state", "Status", "status")),
                    "crud.detail", "items"),
            Related("Recalls", "recall.read",
                    "SELECT r.recall_id AS id, r.reference_no, r.title, r.issued_date, "
                    "IF(r.closed_date IS NULL, 'OPEN', 'CLOSED') AS state FROM recall r "
                    "JOIN recall_lot rl ON rl.recall_id = r.recall_id WHERE rl.lot_id = ?",
                    (("reference_no", "Reference", "text"), ("title", "Title", "text"),
                     ("issued_date", "Issued", "text"), ("state", "Status", "status")),
                    "recalls.detail")]),
    Entity(
        "items", "implant_item", "item_id", "implant item", "Implant items", "upc-scan",
        "stock", "CONCAT('Item ', t.serial_number)",
        [Field("lot_id", "Lot", "lookup", ref="lots"),
         Field("serial_number", "Serial number", maxlen=30),
         Field("status", "Status", "enum", choices=("IN_STOCK", "QUARANTINED", "DISCARDED"),
               default="IN_STOCK")],
        [Column("serial_number", "Serial no.", "t.serial_number"),
         Column("product", "Product", "x.product_name", link="products",
                link_sql="x.product_id"),
         Column("lot", "Lot", "x.lot_number", link="lots", link_sql="t.lot_id"),
         Column("expiry_date", "Expires", "x.expiry_date"),
         Column("usability", "Status", "x.usability", "status")],
        "implant_item t JOIN v_implant_item_state x ON x.item_id = t.item_id",
        ("t.serial_number", "x.lot_number", "x.product_name"), "expiry_date",
        prepare=prepare_item, locked=item_locked,
        related=[
            Related("Implanted in", "surgery.read",
                    SURGERY_LIST + "JOIN implant_item i ON i.surgery_id = s.surgery_id "
                    "WHERE i.item_id = ?", SURGERY_COLUMNS, "surgeries.detail"),
            Related("Follow-ups about this item", "followup.read",
                    "SELECT f.surgery_id AS id, f.visit_date, c.name AS complication, f.severity "
                    "FROM follow_up_item fi JOIN follow_up f ON f.follow_up_id = fi.follow_up_id "
                    "LEFT JOIN complication_type c "
                    "ON c.complication_type_id = f.complication_type_id "
                    "WHERE fi.item_id = ? ORDER BY f.visit_date DESC",
                    (("visit_date", "Visit", "text"), ("complication", "Complication", "text"),
                     ("severity", "Severity", "status")), "surgeries.detail")]),
    Entity(
        "complications", "complication_type", "complication_type_id", "complication type",
        "Complication types", "clipboard2-pulse", "master", "t.name",
        [Field("code", "Code", maxlen=10), Field("name", "Name", maxlen=100),
         Field("is_device_related", "Device-related", "bool", filter=True, default=False,
               help="Counts in the complication rate of a product")],
        [Column("code", "Code", "t.code"), Column("name", "Name", "t.name"),
         Column("is_device_related", "Device-related", "t.is_device_related", "bool"),
         Column("uses", "Follow-ups", "(SELECT COUNT(*) FROM follow_up f WHERE "
                "f.complication_type_id = t.complication_type_id)", "number")],
        "complication_type t", ("t.code", "t.name"), "name"),
    Entity(
        "users", "app_user", "user_id", "user account", "User accounts", "person-gear", "user",
        "t.username",
        [Field("username", "Username", maxlen=50, pattern="[a-z0-9._]{3,50}",
               help="3 to 50 characters: a-z, 0-9, dot, underscore"),
         Field("password", "Password", "password", required=False,
               help="At least 8 characters. When editing, leave empty to keep it."),
         Field("app_role", "Role", "enum",
               choices=("admin", "surgeon", "stock_clerk", "quality_officer"), filter=True),
         Field("staff_id", "Staff member", "ref", ref="staff", required=False),
         Field("is_active", "Active", "bool", filter=True, default=True)],
        [Column("username", "Username", "t.username"), Column("app_role", "Role", "t.app_role",
                                                              "role"),
         Column("staff", "Staff member", "CONCAT(s.first_name, ' ', s.last_name)", link="staff",
                link_sql="t.staff_id"),
         Column("last_login", "Last login", "t.last_login"),
         Column("is_active", "Active", "t.is_active", "bool")],
        "app_user t LEFT JOIN staff s ON s.staff_id = t.staff_id",
        ("t.username", "s.last_name", "s.first_name"), "username", prepare=prepare_user),
]}
