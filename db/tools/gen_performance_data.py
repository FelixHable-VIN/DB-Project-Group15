from pathlib import Path
from datetime import date, datetime, timedelta
import random

# Reproducible generation
rng = random.Random(3030)

TOTAL_SURGERIES = 50000
DEMO_SURGERIES = 258
NEW_SURGERIES = TOTAL_SURGERIES - DEMO_SURGERIES

NEW_PATIENTS = 15000
BATCH_SIZE = 500
SURGERIES_PER_FILE = 5000
BASE_ID = 100000

START_DATE = datetime(2027, 1, 6, 8, 0)

# Generated files are stored outside the Git repository
OUTPUT_DIR = (
    Path(__file__).resolve().parents[3]
    / "performance_data"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# SQL helpers
# --------------------------------------------------

class RawSQL(str):
    pass


def sql_value(value):
    if isinstance(value, RawSQL):
        return str(value)

    if value is None:
        return "NULL"

    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"

    if isinstance(value, (int, float)):
        return str(value)

    return "'" + str(value).replace("'", "''") + "'"


def write_insert(file, table, columns, rows):
    for offset in range(0, len(rows), BATCH_SIZE):
        batch = rows[offset:offset + BATCH_SIZE]

        values = [
            "(" + ", ".join(map(sql_value, row)) + ")"
            for row in batch
        ]

        file.write(
            f"INSERT INTO {table} ({columns}) VALUES\n"
            + ",\n".join(values)
            + ";\n\n"
        )


def start_file(file):
    file.write(
        "USE implant_tracking_perf;\n"
        "START TRANSACTION;\n\n"
    )


def finish_file(file):
    file.write("\nCOMMIT;\n")


# --------------------------------------------------
# Existing staff and operating rooms
# --------------------------------------------------

SURGEONS = {
    1: [1, 2, 3, 4, 5],
    2: [10, 11, 12, 13],
    3: [16, 17, 18],
    4: [22, 23, 24],
    5: [27, 28, 29]
}

NURSES = {
    1: [7, 8, 9],
    2: [14, 15],
    3: [20, 21],
    4: [25, 26],
    5: [30, 31]
}

ROOMS = {
    1: [1, 2],
    2: [6],
    3: [3],
    4: [4],
    5: [5, 7]
}

PROCEDURES = {
    1: [
        ("Total hip arthroplasty", [1, 2]),
        ("Total knee arthroplasty", [3, 4]),
        ("Trauma fixation", [5, 6])
    ],
    2: [
        ("Pacemaker implantation", [7, 8]),
        ("Coronary intervention", [12])
    ],
    3: [
        ("Cardiac valve replacement", [9])
    ],
    4: [
        ("Lumbar spinal fusion", [10, 11])
    ],
    5: [
        ("Endovascular aneurysm repair", [13]),
        ("Vascular stent implantation", [12])
    ]
}


# --------------------------------------------------
# Generate synthetic patients
# --------------------------------------------------

first_names = [
    "Minh", "Linh", "Hung", "Hoa", "Anh",
    "Nam", "Trang", "Long", "Lan", "Tuan"
]

last_names = [
    "Nguyen", "Tran", "Le", "Pham", "Hoang",
    "Vu", "Do", "Bui", "Dang", "Ho"
]

patients = []

for n in range(NEW_PATIENTS):
    patient_id = BASE_ID + n

    mrn = f"MRN{9000000 + n:07d}"
    national_id = f"999{n:09d}"
    iv = f"{rng.getrandbits(128):032x}"

    dob = date(
        rng.randint(1945, 2000),
        rng.randint(1, 12),
        rng.randint(1, 28)
    )

    patients.append((
        patient_id,
        mrn,
        RawSQL(
            f"AES_ENCRYPT('{national_id}', "
            f"@aes_key, UNHEX('{iv}'))"
        ),
        RawSQL(f"UNHEX('{iv}')"),
        RawSQL(
            f"UNHEX(SHA2(CONCAT(@nid_pepper, "
            f"'{national_id}'), 256))"
        ),
        rng.choice(first_names),
        rng.choice(last_names),
        dob,
        rng.choice(["F", "M"])
    ))


# --------------------------------------------------
# Generate implant lots
# --------------------------------------------------

def surgery_time(n):
    slot = n // 5

    return START_DATE + timedelta(
        days=slot // 4,
        hours=2 * (slot % 4)
    )


last_date = surgery_time(NEW_SURGERIES - 1)
months = (
    (last_date.year - START_DATE.year) * 12
    + last_date.month
)

lots = []
lot_mapping = {}
recalled_lots = []

for month in range(months):
    year = 2027 + month // 12
    month_number = month % 12 + 1

    first_day = date(year, month_number, 1)

    for product_id in range(1, 14):
        lot_id = BASE_ID + month * 13 + product_id

        lots.append((
            lot_id,
            product_id,
            f"PERF-{year}-{month_number:02d}-{product_id}",
            first_day - timedelta(days=90),
            first_day + timedelta(days=730),
            first_day - timedelta(days=7)
        ))

        lot_mapping[
            (year, month_number, product_id)
        ] = lot_id

        # Synthetic recall for pacemaker lots from 2027
        if product_id == 7 and year == 2027:
            recalled_lots.append(lot_id)


# --------------------------------------------------
# Write patient and lot reference data
# --------------------------------------------------

reference_path = OUTPUT_DIR / "00_reference_data.sql"

with reference_path.open("w", encoding="utf-8") as file:

    file.write(
        "USE implant_tracking_perf;\n"
        "SET SESSION block_encryption_mode = 'aes-256-cbc';\n"
        "SET @aes_key = UNHEX(SHA2("
        "'group15-demo-key-change-me', 256));\n"
        "SET @nid_pepper = 'group15-demo-pepper';\n"
        "START TRANSACTION;\n\n"
    )

    write_insert(
        file,
        "patient",
        "patient_id, mrn, national_id_enc, "
        "national_id_iv, national_id_hash, "
        "first_name, last_name, date_of_birth, sex",
        patients
    )

    write_insert(
        file,
        "lot",
        "lot_id, product_id, lot_number, "
        "manufacture_date, expiry_date, received_date",
        lots
    )

    finish_file(file)

print(f"Generated: {reference_path.name}")


# --------------------------------------------------
# Generate surgeries and dependent records
# --------------------------------------------------

patient_ids = [
    BASE_ID + n for n in range(NEW_PATIENTS)
]

rng.shuffle(patient_ids)

next_item_id = BASE_ID
next_follow_up_id = BASE_ID

total_implants = 0
total_follow_ups = 0

for offset in range(
    0, NEW_SURGERIES, SURGERIES_PER_FILE
):
    surgeries = []
    teams = []
    implants = []
    follow_ups = []
    follow_up_items = []

    end_offset = min(
        offset + SURGERIES_PER_FILE,
        NEW_SURGERIES
    )

    for n in range(offset, end_offset):

        surgery_id = BASE_ID + n
        department_id = n % 5 + 1

        patient_id = patient_ids[n % NEW_PATIENTS]

        start = surgery_time(n)

        end = start + timedelta(
            minutes=rng.choice([60, 75, 90, 105])
        )

        room_id = rng.choice(ROOMS[department_id])

        procedure_name, product_ids = rng.choice(
            PROCEDURES[department_id]
        )

        status = rng.choices(
            ["COMPLETED", "SCHEDULED",
             "CANCELLED", "IN_PROGRESS"],
            weights=[94, 3, 2, 1]
        )[0]

        urgency = rng.choices(
            ["ELECTIVE", "URGENT", "EMERGENCY"],
            weights=[80, 15, 5]
        )[0]

        surgeries.append((
            surgery_id,
            patient_id,
            room_id,
            department_id,
            procedure_name,
            urgency,
            status,
            start,
            end
        ))

        lead, assistant = rng.sample(
            SURGEONS[department_id], 2
        )

        nurse1, nurse2 = rng.sample(
            NURSES[department_id], 2
        )

        anaesthetist = 31 + department_id

        teams.extend([
            (surgery_id, lead, "LEAD_SURGEON"),
            (surgery_id, assistant, "ASSISTANT_SURGEON"),
            (surgery_id, anaesthetist, "ANAESTHETIST"),
            (surgery_id, nurse1, "SCRUB_NURSE"),
            (surgery_id, nurse2, "CIRCULATING_NURSE")
        ])

        # Only eligible surgeries receive implants
        surgery_items = []

        if status in ("COMPLETED", "IN_PROGRESS"):

            for product_id in product_ids:

                lot_id = lot_mapping[
                    (start.year, start.month, product_id)
                ]

                item_id = next_item_id
                next_item_id += 1

                implants.append((
                    item_id,
                    lot_id,
                    f"PERF-SN-{item_id}",
                    "IMPLANTED",
                    surgery_id,
                    "Benchmark site"
                ))

                surgery_items.append(item_id)

        # Follow-ups for completed surgeries
        if status == "COMPLETED":

            for days_after in [14, 90]:

                complication = (
                    rng.randint(1, 12)
                    if rng.random() < 0.08
                    else None
                )

                severity = (
                    rng.choice(["MILD", "MODERATE", "SEVERE"])
                    if complication is not None
                    else "NONE"
                )

                follow_up_id = next_follow_up_id
                next_follow_up_id += 1

                follow_ups.append((
                    follow_up_id,
                    surgery_id,
                    lead,
                    start.date() + timedelta(days=days_after),
                    complication,
                    severity,
                    False,
                    "Synthetic performance follow-up"
                ))

                if (
                    complication is not None
                    and complication >= 5
                    and surgery_items
                ):
                    follow_up_items.append((
                        follow_up_id,
                        rng.choice(surgery_items)
                    ))

    # Write one SQL file per 5,000 surgeries
    file_number = offset // SURGERIES_PER_FILE + 1

    path = OUTPUT_DIR / f"{file_number:02d}_surgeries.sql"

    with path.open("w", encoding="utf-8") as file:

        start_file(file)

        write_insert(
            file,
            "surgery",
            "surgery_id, patient_id, or_id, "
            "department_id, procedure_name, urgency, "
            "status, start_time, end_time",
            surgeries
        )

        write_insert(
            file,
            "surgery_team",
            "surgery_id, staff_id, team_role",
            teams
        )

        write_insert(
            file,
            "implant_item",
            "item_id, lot_id, serial_number, "
            "status, surgery_id, implant_site",
            implants
        )

        write_insert(
            file,
            "follow_up",
            "follow_up_id, surgery_id, recorded_by, "
            "visit_date, complication_type_id, "
            "severity, revision_required, notes",
            follow_ups
        )

        write_insert(
            file,
            "follow_up_item",
            "follow_up_id, item_id",
            follow_up_items
        )

        finish_file(file)

    total_implants += len(implants)
    total_follow_ups += len(follow_ups)

    print(
        f"Generated: {path.name} "
        f"({len(surgeries)} surgeries)"
    )


# --------------------------------------------------
# Generate additional recall records
# --------------------------------------------------

recall_path = OUTPUT_DIR / "11_recall_data.sql"

with recall_path.open("w", encoding="utf-8") as file:

    start_file(file)

    write_insert(
        file,
        "recall",
        "recall_id, vendor_id, reference_no, title, "
        "reason, recall_class, issued_date, closed_date",
        [(
            BASE_ID,
            2,
            "PERF-RECALL-001",
            "Synthetic pacemaker recall",
            "Performance testing scenario",
            "I",
            date(2028, 1, 1),
            None
        )]
    )

    write_insert(
        file,
        "recall_lot",
        "recall_id, lot_id",
        [(BASE_ID, lot_id) for lot_id in recalled_lots]
    )

    finish_file(file)


print("\nGeneration completed successfully.")
print(f"New surgeries: {NEW_SURGERIES:,}")
print(f"Total surgeries: {TOTAL_SURGERIES:,}")
print(f"New patients: {NEW_PATIENTS:,}")
print(f"New team records: {NEW_SURGERIES * 5:,}")
print(f"New implants: {total_implants:,}")
print(f"New follow-ups: {total_follow_ups:,}")
print(f"Output directory: {OUTPUT_DIR}")