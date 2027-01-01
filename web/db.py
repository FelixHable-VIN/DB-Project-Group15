"""Database access. Every statement is a server-side prepared statement.

Use ? as the placeholder. Values never go into the SQL text; the only parts of
a statement that are built in Python are column names from fixed lists.
"""
from contextlib import contextmanager

import mysql.connector
from flask import current_app, g
from mysql.connector import errorcode, errors


class Unavailable(Exception):
    """MySQL cannot be reached."""


class RuleError(Exception):
    """A business rule was broken; the message is meant for the user."""


def init_app(app):
    app.teardown_appcontext(close)


def connection():
    if "db" not in g:
        cfg = current_app.config
        user = g.get("user")
        account = user["app_role"] if user else "auth"
        name, password = cfg["DB_ACCOUNTS"].get(account, (cfg["DB_USER"], cfg["DB_PASSWORD"]))
        try:
            g.db = mysql.connector.connect(
                host=cfg["DB_HOST"], port=cfg["DB_PORT"], user=name,
                password=password, database=cfg["DB_NAME"],
                charset="utf8mb4", autocommit=True, connection_timeout=5,
                # The C extension can crash the whole server process when two
                # requests run at the same time, so use the Python version.
                use_pure=True)
        except errors.Error as exc:
            current_app.logger.error("MySQL connection failed: %s", exc)
            raise Unavailable from exc
        if user:
            # Read by the audit triggers.
            execute("SET @app_user_id = ?", (user["user_id"],))
    return g.db


def close(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()
        g.pop("cursors", None)


def run(sql, params, **kind):
    """Prepare and execute one statement.

    The cursor stays open until the connection is closed at the end of the
    request: closing it here would add about 40 ms to the next statement
    (the close message has no reply, so TCP delays the message after it).
    """
    cur = connection().cursor(prepared=True, **kind)
    g.setdefault("cursors", []).append(cur)
    cur.execute(sql, tuple(params))
    return cur


def query(sql, params=()):
    return run(sql, params, dictionary=True).fetchall()


def one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else None


def value(sql, params=()):
    row = one(sql, params)
    return next(iter(row.values())) if row else None


def execute(sql, params=()):
    """Run an INSERT, UPDATE, DELETE or SET. Returns (lastrowid, rowcount)."""
    cur = run(sql, params)
    return cur.lastrowid, cur.rowcount


def call_query(procedure, argument):
    """CALL a procedure that has one argument and returns rows.

    The driver cannot read rows from a prepared CALL, so only the argument goes
    through a prepared statement, into a session variable.
    """
    execute("SET @argument = ?", (argument,))
    cur = connection().cursor(dictionary=True)
    cur.execute(f"CALL {procedure}(@argument)")
    rows = cur.fetchall()
    while cur.nextset():      # the status that MySQL sends after the rows
        pass
    cur.close()
    return rows


@contextmanager
def transaction():
    conn = connection()
    # READ COMMITTED so that checks made after taking a lock see the latest data.
    conn.start_transaction(isolation_level="READ COMMITTED")
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def set_encryption_key():
    """Prepare this session for AES_ENCRYPT / AES_DECRYPT of the national ID."""
    execute("SET SESSION block_encryption_mode = 'aes-256-cbc'")
    execute("SET @aes_key = UNHEX(SHA2(?, 256))", (current_app.config["AES_KEY"],))


CONSTRAINTS = {
    "uq_department_code": "This department code is already in use.",
    "uq_department_name": "This department name is already in use.",
    "uq_staff_license": "This licence number is already in use.",
    "uq_staff_email": "This e-mail address is already in use.",
    "uq_or_code": "This room code is already in use.",
    "uq_patient_mrn": "This medical record number is already in use.",
    "uq_patient_national_id": "A patient with this national ID already exists.",
    "uq_vendor_name": "This vendor already exists.",
    "uq_product_catalog": "This vendor already has a product with this catalogue number.",
    "uq_product_gtin": "This GTIN is already in use.",
    "uq_lot_number": "This lot number already exists for the product.",
    "uq_item_serial": "This serial number already exists in the lot.",
    "uq_complication_code": "This code is already in use.",
    "uq_complication_name": "This name is already in use.",
    "uq_recall_reference": "This vendor already has a recall with this reference number.",
    "uq_app_user_name": "This username is already in use.",
    "uq_app_user_staff": "This staff member already has an account.",
    "uq_one_lead_surgeon": "A surgery can have only one lead surgeon.",
    "pk_surgery_team": "A staff member can be in the team only once.",
    "ck_department_code": "The code must have 2 to 10 capital letters.",
    "ck_staff_email": "The e-mail address is not valid.",
    "ck_or_floor": "The floor must be between -3 and 30.",
    "ck_patient_mrn": "The MRN must be MRN followed by 7 digits.",
    "ck_patient_dob": "The date of birth must be after 1900.",
    "ck_vendor_country": "The country must be a two-letter code such as DE.",
    "ck_product_gtin": "The GTIN must have 14 digits.",
    "ck_lot_expiry": "The expiry date must be after the manufacturing date.",
    "ck_lot_received": "The lot cannot be received before it was manufactured.",
    "ck_surgery_time": "The end must be after the start.",
    "ck_surgery_duration": "A surgery can last at most 24 hours.",
    "ck_item_status_surgery": "This status does not fit: only implanted items belong to a surgery.",
    "ck_fu_severity": "Choose a severity if there is a complication, and none otherwise.",
    "ck_fu_revision": "A revision needs a complication.",
    "ck_recall_closed": "The recall cannot be closed before it was issued.",
    "ck_app_user_name": "The username needs 3 to 50 characters: a-z, 0-9, dot, underscore.",
}


def message_for(exc):
    """Turn a MySQL error into a sentence for the user, or None if unexpected."""
    text = exc.msg or ""
    for name, message in CONSTRAINTS.items():
        if name in text:
            return message
    if exc.sqlstate == "45000":        # SIGNAL from a trigger or procedure
        return text
    return {
        errorcode.ER_ROW_IS_REFERENCED_2:
            "This record is still used by other records, so it cannot be deleted.",
        errorcode.ER_NO_REFERENCED_ROW_2: "A selected record does not exist any more.",
        errorcode.ER_DUP_ENTRY: "This record already exists.",
        errorcode.ER_CHECK_CONSTRAINT_VIOLATED: "A value breaks a rule of the database.",
        errorcode.ER_DATA_TOO_LONG: "A value is too long.",
        errorcode.ER_WARN_DATA_OUT_OF_RANGE: "A number is out of range.",
        errorcode.ER_LOCK_DEADLOCK: "Somebody else changed the same data. Please try again.",
        errorcode.ER_LOCK_WAIT_TIMEOUT: "Somebody else is changing the same data. Please try again.",
        errorcode.ER_TABLEACCESS_DENIED_ERROR: "Your database account does not allow this action.",
        errorcode.ER_COLUMNACCESS_DENIED_ERROR: "Your database account does not allow this action.",
        errorcode.ER_PROCACCESS_DENIED_ERROR: "Your database account does not allow this action.",
    }.get(exc.errno)


@contextmanager
def friendly_errors():
    """Raise RuleError instead of a MySQL error the user can do something about."""
    try:
        yield
    except errors.Error as exc:
        message = message_for(exc)
        if message is None:
            raise
        raise RuleError(message) from exc
