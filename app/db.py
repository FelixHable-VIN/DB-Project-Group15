import os

import mysql.connector
from dotenv import load_dotenv

load_dotenv()  # reads the .env file

# account name -> (MySQL user, variable in .env that holds its password)
ACCOUNTS = {
    "auth": ("app_auth", "DB_PASS_AUTH"),
    "admin": ("app_admin", "DB_PASS_ADMIN"),
    "surgeon": ("app_surgeon", "DB_PASS_SURGEON"),
    "stock_clerk": ("app_stock", "DB_PASS_STOCK"),
    "quality_officer": ("app_quality", "DB_PASS_QUALITY"),
}


def get_connection(role):
    """Open a connection using the MySQL account that matches the role."""
    user, password_variable = ACCOUNTS[role]
    return mysql.connector.connect(
        host="localhost",
        database="implant_tracking",
        user=user,
        password=os.environ[password_variable],
    )
