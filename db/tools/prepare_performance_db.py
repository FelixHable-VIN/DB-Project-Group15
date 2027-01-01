from pathlib import Path
import re
import tempfile

DB_DIR = Path(__file__).resolve().parents[1]

SOURCE_DATABASE = "implant_tracking"
TARGET_DATABASE = "implant_tracking_perf"

SQL_FILES = [
    "01_schema.sql",
    "02_sample_data.sql",
    "03_views.sql",
    "06_validation_triggers.sql",
    "07_audit_triggers.sql",
    "08_stored_procedures.sql",
    "09_additional_views.sql",
]

output_parts = []

for filename in SQL_FILES:
    path = DB_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    sql = path.read_text(encoding="utf-8-sig")
    # Standardize trigger and procedure delimiters
    sql = re.sub(r"//[ \t]*$", "$$", sql, flags=re.MULTILINE)

    # Redirect SQL to the performance database
    sql = re.sub(
        r"\bimplant_tracking\b",
        TARGET_DATABASE,
        sql,
        flags=re.IGNORECASE
    )

    # Ensure the original database name is not present
    if re.search(
        r"\bimplant_tracking\b",
        sql,
        flags=re.IGNORECASE
    ):
        raise ValueError(f"Unsafe database reference: {filename}")

    output_parts.append(
        f"\n-- {filename}\n{sql}\n"
    )

    print(f"Processed: {filename}")

output_path = (
    Path(tempfile.gettempdir())
    / "group15_performance_setup.sql"
)

output_path.write_text(
    "\n\n".join(output_parts),
    encoding="utf-8"
)

print("\nPerformance setup SQL generated successfully.")
print(f"Target database: {TARGET_DATABASE}")
print(f"Output file: {output_path}")