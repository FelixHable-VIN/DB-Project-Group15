# Web app (backend and security)

Flask app for the implant tracking database.

## Setup (Windows)

1. Run `db/01_schema.sql`, `02_sample_data.sql`, `03_views.sql`, then `04_security.sql`.
   Change the `ChangeMe` passwords in your own copy of `04_security.sql` first.
   If `DELIMITER` causes error 1064, start the MySQL client with `--commands`.
2. In this folder:

       py -m venv .venv
       .venv\Scripts\activate
       python -m pip install flask mysql-connector-python python-dotenv
       copy env.example.txt .env

3. Fill in `.env`. Never commit it.

   | Variable | Value |
   |---|---|
   | `DB_PASS_AUTH`, `DB_PASS_ADMIN`, `DB_PASS_SURGEON`, `DB_PASS_STOCK`, `DB_PASS_QUALITY` | Passwords set in `04_security.sql` |
   | `SECRET_KEY` | Any long random string |
   | `AES_KEY`, `NID_PEPPER` | Must match the values in `db/02_sample_data.sql` |

4. Run `python app.py` and open http://127.0.0.1:5000

Demo logins include `admin`, `stock.clerk` and `quality.officer` (password `Demo@2026`).

## Pages

| Page | Roles |
|---|---|
| `/stock` | admin, surgeon, stock_clerk, quality_officer |
| `/recalls` | admin, surgeon, quality_officer |
| `/patients` | admin |

## Security

- One MySQL account per role, with limited privileges
- Salted SHA-256 password hashes
- AES-256 encryption for national IDs, with a peppered hash for search
- Parameterized queries for user input, CSRF tokens, escaped HTML output

## Known limitations

- No limit on login attempts, and no HTTPS
- SHA-256 is weaker for passwords than bcrypt or Argon2
- The sample data uses a demo encryption key that is visible in the repository
- Surgery registration and the audit log are not in this app; they are in the web interface in `web/`
