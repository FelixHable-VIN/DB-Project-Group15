"""Settings, all read from environment variables or from app/.env."""
import os

from app.db import ACCOUNTS  # also loads app/.env


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 1024 * 1024

    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_PORT = int(os.environ.get("DB_PORT", "3306"))
    DB_NAME = os.environ.get("DB_NAME", "implant_tracking")

    # One MySQL account per application role, plus "auth" for the login.
    # The names come from app/db.py, the passwords from app/.env.
    DB_ACCOUNTS = {account: (user, os.environ[variable])
                   for account, (user, variable) in ACCOUNTS.items()
                   if os.environ.get(variable)}

    # Used only for accounts without a password in app/.env, for example to
    # try the application before db/04_security.sql has been run.
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")

    # The defaults are the demo values used by db/02_sample_data.sql.
    AES_KEY = os.environ.get("AES_KEY", "group15-demo-key-change-me")
    NID_PEPPER = os.environ.get("NID_PEPPER", "group15-demo-pepper")
