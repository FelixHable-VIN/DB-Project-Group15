"""The tests build their own database, implant_tracking_test, from the scripts in db/.

They need the mysql command-line client and an account that may create databases:
TEST_DB_USER, TEST_DB_PASSWORD, DB_HOST, DB_PORT.
"""
import os
import re
import subprocess
from pathlib import Path

import mysql.connector
import pytest

from app.db import ACCOUNTS
from web import create_app

ROOT = Path(__file__).resolve().parents[2]
NAME = "implant_tracking_test"
USER = os.environ.get("TEST_DB_USER", "root")
PASSWORD = os.environ.get("TEST_DB_PASSWORD", "")
HOST = os.environ.get("DB_HOST", "127.0.0.1")
PORT = os.environ.get("DB_PORT", "3306")
SCRIPTS = ("01_schema.sql", "02_sample_data.sql", "03_views.sql",
           "04_security.sql", "04b_web_grants.sql", "06_validation_triggers.sql",
           "07_audit_triggers.sql", "08_stored_procedures.sql", "09_additional_views.sql",
           "11_application_indexes.sql", "12_web_procedure_grants.sql")
ROLES = ("admin", "surgeon", "stock_clerk", "quality_officer")
USERS = ("auth", "admin", "surgeon", "stock", "quality")


def run_script(sql):
    subprocess.run(["mysql", "-h", HOST, "-P", PORT, "-u", USER,
                    "--default-character-set=utf8mb4"],
                   input=sql.encode(), check=True, env={**os.environ, "MYSQL_PWD": PASSWORD})


def drop_accounts():
    run_script("DROP USER IF EXISTS " + ", ".join(f"'test_{u}'@'localhost'" for u in USERS)
          + "; DROP ROLE IF EXISTS " + ", ".join(f"'test_{r}'" for r in ROLES) + ";")


@pytest.fixture(scope="session")
def app():
    """The application on the test database, with one MySQL account per role.

    Roles and accounts get a test_ name, so the real ones are not touched.
    """
    sql = "\n".join((ROOT / "db" / s).read_text(encoding="utf-8") for s in SCRIPTS)
    sql = re.sub(r"\bimplant_tracking\b", NAME, sql)
    head, security = sql.split("-- 04_security.sql", 1)
    security = re.sub(rf"'({'|'.join(ROLES)})'", r"'test_\1'", security)
    security = re.sub(r"'app_(\w+)'@", r"'test_\1'@", security)
    drop_accounts()
    run_script(head + "-- " + security)
    passwords = dict(re.findall(r"'(test_\w+)'@'localhost'\s+IDENTIFIED BY '([^']+)'", security))
    accounts = {role: (name.replace("app_", "test_"), passwords[name.replace("app_", "test_")])
                for role, (name, _) in ACCOUNTS.items()}
    yield create_app({"TESTING": True, "SECRET_KEY": "test", "DB_NAME": NAME, "DB_HOST": HOST,
                      "DB_PORT": int(PORT), "DB_USER": USER, "DB_PASSWORD": PASSWORD,
                      "DB_ACCOUNTS": accounts})
    drop_accounts()


class Browser:
    """Test client that adds the CSRF token to every form."""

    def __init__(self, app, username, password="Demo@2026"):
        self.client = app.test_client()
        self.client.get("/login")
        self.response = self.post("/login", username=username, password=password)

    def get(self, url):
        return self.client.get(url)

    def post(self, url, **data):
        with self.client.session_transaction() as session:
            token = session.get("csrf", "")
        return self.client.post(url, data={"csrf_token": token, **data}, follow_redirects=True)


@pytest.fixture(scope="session")
def admin(app):
    return Browser(app, "admin")


@pytest.fixture(scope="session")
def surgeon(app):
    return Browser(app, "ngan.tran.1")


@pytest.fixture(scope="session")
def clerk(app):
    return Browser(app, "stock.clerk")


@pytest.fixture(scope="session")
def quality(app):
    return Browser(app, "quality.officer")


class Database:
    """Direct access to the test database, outside the application."""

    def __init__(self):
        self.conn = mysql.connector.connect(host=HOST, port=int(PORT), user=USER, database=NAME,
                                            password=PASSWORD, autocommit=True, use_pure=True)

    def query(self, sql, params=()):
        cursor = self.conn.cursor(prepared=True, dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchall()

    def one(self, sql, params=()):
        return next(iter(self.query(sql, params)), None)

    def value(self, sql, params=()):
        row = self.one(sql, params)
        return next(iter(row.values())) if row else None

    def execute(self, sql, params=()):
        cursor = self.conn.cursor(prepared=True)
        cursor.execute(sql, params)
        return cursor.lastrowid, cursor.rowcount


@pytest.fixture
def sql(app):
    database = Database()
    yield database
    database.conn.close()
