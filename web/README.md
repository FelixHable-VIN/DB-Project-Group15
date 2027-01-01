# Web interface

Flask, Jinja2, Bootstrap 5 and Chart.js on top of the `implant_tracking` database. Bootstrap, Bootstrap Icons and Chart.js are included in `static/vendor`, so the application also works without internet.

It uses the login, the MySQL accounts and the encryption settings of `app/`. The accounts come from `app/db.py`, the passwords and keys from `app/.env`.

## Start

1. Run the scripts in `db/` as root, in this order: `01_schema.sql`, `02_sample_data.sql`, `03_views.sql`, `04_security.sql`, `04b_web_grants.sql`, `06_validation_triggers.sql`, `07_audit_triggers.sql`, `08_stored_procedures.sql`, `09_additional_views.sql`, `11_application_indexes.sql`, `12_web_procedure_grants.sql`. (`10_performance_indexes.sql` is only for the performance database.) After running `08` again, run `12` again too.
2. Create `app/.env` as described in [app/README.md](../app/README.md).
3. From the repository root:

```bash
python -m venv .venv
.venv\Scripts\activate              # macOS, Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
flask --app web run                 # http://127.0.0.1:5000
```

Demo accounts, all with the password `Demo@2026`: `admin`, `ngan.tran.1` (surgeon), `stock.clerk`, `quality.officer`.

Optional variables: `DB_HOST`, `DB_PORT` and `DB_NAME` (default `localhost`, `3306`, `implant_tracking`). `DB_USER` and `DB_PASSWORD` are used for every account that has no password in `app/.env`. Without `SECRET_KEY`, a restart signs everybody out. Without `AES_KEY` and `NID_PEPPER`, the demo values of `db/02_sample_data.sql` are used.

## Structure

| File | Content |
|---|---|
| `db.py` | Connection, prepared statements, transactions, error messages |
| `security.py` | Login check, permissions per role, CSRF token |
| `services.py` | Writes across several tables: surgery, implants, follow-up, recall, stock |
| `entities.py`, `views/crud.py` | Description of the master data tables, and the generic CRUD pages built from it |
| `views/` | One file per area |
| `tests/` | End-to-end tests |

## Where the other parts connect

- **Stored procedures:** surgeries are saved with `CALL register_surgery` and `CALL update_surgery`, and the recall page reads `CALL recall_impact`. `services.py` checks the input first, so that the message can name the room, person or implant. Pages show the message of a `SIGNAL SQLSTATE '45000'` to the user.
- **Triggers:** `services.py` and `entities.py` already check most of the rules listed in `db/normalization.md`, so that users get a clear message. Triggers can enforce the same rules in addition. `@app_user_id` is set on every connection of a signed-in user for the audit triggers.
- **MySQL privileges:** every role uses its own MySQL account. `PERMISSIONS` in `security.py` decides which pages a role sees, and the grants in `04_security.sql`, `04b_web_grants.sql` and `12_web_procedure_grants.sql` enforce it in the database.

## Tests

The tests build their own database, `implant_tracking_test`, with their own MySQL accounts, and remove the accounts at the end. They need the `mysql` command-line client and a MySQL administrator account.

```bash
TEST_DB_USER=root TEST_DB_PASSWORD=... python -m pytest web/tests
```
