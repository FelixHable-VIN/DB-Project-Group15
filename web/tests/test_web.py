"""End-to-end tests of the web interface against a real MySQL database."""
import html
import re
from datetime import date, datetime, timedelta

import pytest

from .conftest import Browser

TODAY = date.today()


def text(response):
    return html.unescape(response.get_data(as_text=True))


# ------------------------------------------------------------ login and roles

def test_login_is_required(app):
    response = app.test_client().get("/surgeries?status=COMPLETED")
    assert response.status_code == 302 and "/login?next=" in response.location


@pytest.mark.parametrize("name, password", [
    ("admin", "wrong"), ("nobody", "Demo@2026"), ("old.account", "Demo@2026"),
    ("admin' OR '1'='1", "x"), ("admin", "' OR 1=1 -- ")])
def test_login_rejected(app, name, password):
    assert "Wrong username or password" in text(Browser(app, name, password).response)


def test_no_redirect_to_other_sites(app):
    for target in ("//evil.example", "https://evil.example", "/\\evil.example"):
        client = app.test_client()
        client.get("/login")
        with client.session_transaction() as session:
            token = session["csrf"]
        response = client.post("/login", query_string={"next": target}, data={
            "csrf_token": token, "username": "admin", "password": "Demo@2026"})
        assert response.location == "/"


def test_post_without_token_is_rejected(admin):
    assert admin.client.post("/data/vendors/1/delete").status_code == 400


@pytest.mark.parametrize("role, allowed, denied", [
    ("surgeon", ["/surgeries", "/follow-ups", "/data/patients", "/analytics"],
     ["/audit", "/data/users", "/data/patients/new", "/data/vendors/new", "/recalls/new"]),
    ("clerk", ["/stock", "/data/lots/new", "/recalls/3"],
     ["/surgeries", "/surgeries/1", "/data/patients", "/data/patients/1", "/follow-ups",
      "/analytics", "/lookup/patients?q=a", "/recalls/3?format=csv", "/audit", "/data/staff"]),
    ("quality", ["/recalls/new", "/analytics", "/audit", "/recalls/3?format=csv"],
     ["/data/users", "/data/patients", "/data/lots/new", "/surgeries/new"]),
])
def test_role_access(request, role, allowed, denied):
    browser = request.getfixturevalue(role)
    assert {u: browser.get(u).status_code for u in allowed} == dict.fromkeys(allowed, 200)
    assert {u: browser.get(u).status_code for u in denied} == dict.fromkeys(denied, 403)


def test_clerk_sees_no_patient_in_recall(clerk, quality, sql):
    name = sql.value("SELECT patient_last_name FROM v_recall_impact WHERE recall_id = 3 LIMIT 1")
    mrn = sql.value("SELECT mrn FROM v_recall_impact WHERE recall_id = 3 LIMIT 1")
    assert mrn in text(quality.get("/recalls/3")) and name in text(quality.get("/recalls/3"))
    assert mrn not in text(clerk.get("/recalls/3"))


@pytest.mark.parametrize("role", ["admin", "surgeon", "clerk", "quality"])
def test_every_link_works(request, role):
    """Follow every link a role can see. Detail pages: a few per kind."""
    browser = request.getfixturevalue(role)
    queue, seen, kinds, broken = ["/"], {"/"}, {}, []
    while queue:
        url = queue.pop()
        response = browser.get(url)
        if response.status_code != 200:
            broken.append((url, response.status_code))
        if response.mimetype != "text/html":
            continue
        for link in re.findall(r'<a [^>]*href="(/[^"]*)"', response.get_data(as_text=True)):
            link = html.unescape(link)
            kind = re.sub(r"=[^&]*", "=", re.sub(r"\d+", "N", link))
            if link not in seen and kinds.get(kind, 0) < 4:
                seen.add(link)
                kinds[kind] = kinds.get(kind, 0) + 1
                queue.append(link)
    assert broken == []
    assert len(seen) > 40


# ------------------------------------------------------------ master data

def test_crud_vendor(admin, sql):
    page = admin.post("/data/vendors/new", name="Test & Söhne <b>", country="DE",
                      contact_email="", phone="")
    assert "The vendor was saved" in text(page)
    assert "<b>" not in page.get_data(as_text=True).split("<h1>")[1].split("</h1>")[0]
    vendor = sql.value("SELECT vendor_id FROM vendor WHERE name = ?", ("Test & Söhne <b>",))
    assert "already exists" in text(admin.post("/data/vendors/new", name="Test & Söhne <b>",
                                               country="DE"))
    assert "Country is not valid" in text(admin.post("/data/vendors/new", name="Y", country="de"))
    admin.post(f"/data/vendors/{vendor}/edit", name="Renamed", country="FR")
    row = sql.one("SELECT name, country, phone FROM vendor WHERE vendor_id = ?", (vendor,))
    assert row == {"name": "Renamed", "country": "FR", "phone": None}
    assert "was deleted" in text(admin.post(f"/data/vendors/{vendor}/delete"))
    assert admin.get(f"/data/vendors/{vendor}").status_code == 404


def test_used_record_cannot_be_deleted(admin, sql):
    assert "still used by other records" in text(admin.post("/data/vendors/1/delete"))
    assert sql.value("SELECT COUNT(*) FROM vendor WHERE vendor_id = 1") == 1


def test_search_filter_sort(admin, sql):
    page = text(admin.get("/data/products?category=HIP&sort=name&dir=desc"))
    names = [r["name"] for r in sql.query(
        "SELECT name FROM product WHERE category = 'HIP' ORDER BY name DESC")]
    positions = [page.index(f">{n}</td>") for n in names]
    assert positions == sorted(positions) and len(names) > 1
    assert f"of {len(names)} records" in page
    assert "No records match" in text(admin.get("/data/products?q=100%25"))
    assert admin.get("/data/products?sort=name;DROP TABLE x&dir=evil&page=-4").status_code == 200


def test_patient_encryption(admin, sql):
    page = admin.post("/data/patients/new", mrn="MRN9999999", national_id="099123456789",
                      first_name="Ánh", last_name="Test", date_of_birth="1980-02-29", sex="F")
    assert "was saved" in text(page) and "099123456789" not in text(page)
    row = sql.one("SELECT * FROM patient WHERE mrn = 'MRN9999999'")
    assert b"099123456789" not in bytes(row["national_id_enc"])
    shown = admin.post(f"/data/patients/{row['patient_id']}/national-id")
    assert "National ID: 099123456789" in text(shown)
    # Demo data was encrypted by Felix's script and must be readable as well.
    assert "National ID: 040070810102" in text(admin.post("/data/patients/1/national-id"))
    assert "MRN9999999" in text(admin.get("/data/patients?q=099123456789"))
    assert "national ID already exists" in text(admin.post(
        "/data/patients/new", mrn="MRN9999998", national_id="099123456789", first_name="A",
        last_name="B", date_of_birth="1980-01-01", sex="F"))
    # Editing without a national ID keeps the old one.
    admin.post(f"/data/patients/{row['patient_id']}/edit", mrn="MRN9999999", national_id="",
               first_name="Ánh", last_name="Changed", date_of_birth="1980-02-29", sex="F")
    after = sql.one("SELECT * FROM patient WHERE mrn = 'MRN9999999'")
    assert after["last_name"] == "Changed"
    assert after["national_id_enc"] == row["national_id_enc"]


def test_user_account(app, admin, sql):
    form = {"username": "new.user", "app_role": "stock_clerk", "is_active": "1"}
    assert "needs a password" in text(admin.post("/data/users/new", **form))
    admin.post("/data/users/new", password="S3cret-pass", **form)
    user = sql.one("SELECT * FROM app_user WHERE username = 'new.user'")
    assert "S3cret" not in str(user)
    browser = Browser(app, "new.user", "S3cret-pass")
    assert browser.get("/stock").status_code == 200
    # Deactivation ends a session that is already open.
    admin.post(f"/data/users/{user['user_id']}/edit", username="new.user", app_role="stock_clerk")
    assert browser.get("/stock").status_code == 302
    own = sql.value("SELECT user_id FROM app_user WHERE username = 'admin'")
    assert "cannot deactivate" in text(admin.post(f"/data/users/{own}/edit", username="admin",
                                                  app_role="admin"))
    assert "cannot delete your own" in text(admin.post(f"/data/users/{own}/delete"))


def test_supervisor_cycle(admin, sql):
    row = sql.one("SELECT * FROM staff WHERE staff_id = 1")
    form = {k: str(row[k]) for k in ("first_name", "last_name", "staff_type", "department_id",
                                     "license_no", "email", "hire_date")}
    assert "themselves" in text(admin.post("/data/staff/1/edit", supervisor_id="1", **form))
    assert "already reports" in text(admin.post("/data/staff/1/edit", supervisor_id="2", **form))


# ------------------------------------------------------------ surgeries

def surgery_form(start, **changes):
    form = {"patient_id": "1", "or_id": "1", "department_id": "1", "procedure_name": "Test hip",
            "urgency": "ELECTIVE", "status": "COMPLETED",
            "start_time": start.isoformat(timespec="minutes"),
            "end_time": (start + timedelta(hours=2)).isoformat(timespec="minutes"),
            "team_staff": ["1", "33"], "team_role": ["LEAD_SURGEON", "ANAESTHETIST"]}
    return {**form, **changes}


@pytest.fixture
def usable(sql):
    return sql.query("SELECT item_id, serial_number FROM v_implant_item_state "
                     "WHERE usability = 'USABLE' AND expiry_date > CURDATE() + INTERVAL 200 DAY "
                     "ORDER BY item_id LIMIT 3")


def count(sql, table="surgery"):
    return sql.value(f"SELECT COUNT(*) FROM {table}")


def test_register_surgery_with_implants(surgeon, sql, usable):
    start = datetime.combine(TODAY - timedelta(days=1), datetime.min.time().replace(hour=2))
    page = surgeon.post("/surgeries/new", **surgery_form(
        start, item_id=[str(i["item_id"]) for i in usable[:2]], item_site=["left hip", ""]))
    assert "The surgery was registered" in text(page)
    surgery = sql.value("SELECT MAX(surgery_id) FROM surgery")
    items = sql.query("SELECT status, implant_site FROM implant_item WHERE surgery_id = ? "
                      "ORDER BY item_id", (surgery,))
    assert items == [{"status": "IMPLANTED", "implant_site": "left hip"},
                     {"status": "IMPLANTED", "implant_site": None}]
    assert sql.value("SELECT COUNT(*) FROM surgery_team WHERE surgery_id = ?", (surgery,)) == 2

    before = count(sql)
    again = surgeon.post("/surgeries/new", **surgery_form(start + timedelta(hours=1)))
    assert "already booked" in text(again)
    other_room = surgeon.post("/surgeries/new", **surgery_form(start + timedelta(hours=1), or_id="2"))
    assert "already in another surgery" in text(other_room)
    # Back to back is not an overlap, but the used implant rolls the whole surgery back.
    reused = surgeon.post("/surgeries/new", **surgery_form(
        start + timedelta(hours=2), item_id=[str(usable[2]["item_id"]), str(usable[0]["item_id"])],
        item_site=["", ""]))
    assert "not in stock any more" in text(reused)
    assert count(sql) == before
    assert sql.value("SELECT status FROM implant_item WHERE item_id = ?",
                     (usable[2]["item_id"],)) == "IN_STOCK"

    # A surgery with implants cannot be cancelled or deleted.
    assert "has implants" in text(surgeon.post(f"/surgeries/{surgery}/edit",
                                               **surgery_form(start, status="CANCELLED")))
    assert surgeon.post(f"/surgeries/{surgery}/delete").status_code == 403

    # Edit the time; the surgery does not clash with itself.
    page = surgeon.post(f"/surgeries/{surgery}/edit", **surgery_form(
        start, procedure_name="Changed", team_staff=["2"], team_role=["LEAD_SURGEON"]))
    assert "The surgery was saved" in text(page) and "Changed" in text(page)

    # Follow-up about one implant.
    form = {"visit_date": TODAY.isoformat(), "recorded_by": "1", "complication_type_id": "5",
            "severity": "MILD", "item_id": str(usable[0]["item_id"])}
    assert "follow-up was saved" in text(surgeon.post(f"/follow-ups/new/{surgery}", **form))
    follow_up = sql.value("SELECT MAX(follow_up_id) FROM follow_up")
    early = surgeon.post(f"/follow-ups/{follow_up}/edit",
                         **{**form, "visit_date": (start - timedelta(days=2)).date().isoformat()})
    assert "cannot be before the surgery" in text(early)
    wrong = surgeon.post(f"/follow-ups/{follow_up}/edit", **{**form, "item_id": "1"})
    assert "not implanted in the surgery" in text(wrong)
    page = surgeon.post(f"/follow-ups/{follow_up}/edit", **{**form, "complication_type_id": ""})
    assert "follow-up was saved" in text(page)
    assert sql.one("SELECT severity, complication_type_id FROM follow_up WHERE follow_up_id = ?",
                   (follow_up,)) == {"severity": "NONE", "complication_type_id": None}

    explant = f"/surgeries/{surgery}/implants/{usable[1]['item_id']}/explant"
    assert "marked as explanted" in text(surgeon.post(explant))
    assert "Only an implanted item" in text(surgeon.post(explant))


@pytest.mark.parametrize("changes, message", [
    ({"team_role": ["ANAESTHETIST", "SCRUB_NURSE"]}, "exactly one lead surgeon"),
    ({"team_role": ["LEAD_SURGEON", "LEAD_SURGEON"]}, "exactly one lead surgeon"),
    ({"team_staff": ["1", "1"]}, "only once"),
    ({"team_staff": ["33", "1"]}, "not a surgeon"),
    ({"patient_id": ""}, "Patient is required"),
    ({"patient_id": "999999"}, "does not exist any more"),
    ({"status": "SCHEDULED", "item_id": "1", "item_site": ""}, "in progress or completed"),
    ({"end_time": "2026-01-01T00:00"}, "end must be after the start"),
])
def test_invalid_surgery(surgeon, sql, changes, message):
    before = count(sql)
    start = datetime.combine(TODAY - timedelta(days=2), datetime.min.time().replace(hour=1))
    page = surgeon.post("/surgeries/new", **surgery_form(start, **changes))
    assert page.status_code == 422 and message in text(page)
    assert "Test hip" in text(page), "the form keeps what was typed"
    assert count(sql) == before


def test_completed_surgery_in_the_future(surgeon):
    start = datetime.combine(TODAY + timedelta(days=30), datetime.min.time())
    assert "starts in the future" in text(surgeon.post("/surgeries/new", **surgery_form(start)))


def test_surgeries_and_recalls_use_the_stored_procedures(surgeon, admin, quality, sql):
    """Counts the calls in MySQL, for every role that is allowed to make them."""
    def calls(name):
        return sql.value("SELECT COALESCE(SUM(count_star), 0) FROM "
                         "performance_schema.events_statements_summary_by_program WHERE "
                         "object_type = 'PROCEDURE' AND object_schema = DATABASE() "
                         "AND object_name = ?", (name,))
    for browser, day in ((surgeon, 40), (admin, 41)):
        start = datetime.combine(TODAY + timedelta(days=day), datetime.min.time())
        new, changed = calls("register_surgery"), calls("update_surgery")
        form = surgery_form(start, status="SCHEDULED")
        assert "Test hip" in text(browser.post("/surgeries/new", **form))
        surgery = sql.value("SELECT MAX(surgery_id) FROM surgery")
        assert sql.value("SELECT start_time FROM surgery WHERE surgery_id = ?", (surgery,)) == start
        assert "was saved" in text(browser.post(f"/surgeries/{surgery}/edit", **form))
        assert (calls("register_surgery"), calls("update_surgery")) == (new + 1, changed + 1)
    for browser in (surgeon, admin, quality):
        before = calls("recall_impact")
        assert browser.get("/recalls/3").status_code == 200
        assert calls("recall_impact") == before + 1


def test_inactive_staff_cannot_join_a_team(surgeon, sql):
    before = count(sql)
    sql.execute("UPDATE staff SET is_active = FALSE WHERE staff_id = 2")
    start = datetime.combine(TODAY + timedelta(days=42), datetime.min.time())
    page = surgeon.post("/surgeries/new", **surgery_form(
        start, status="SCHEDULED", team_staff=["2"], team_role=["LEAD_SURGEON"]))
    sql.execute("UPDATE staff SET is_active = TRUE WHERE staff_id = 2")
    assert "is inactive" in text(page) and count(sql) == before


def test_recalled_and_expired_items_are_refused(surgeon, sql):
    done = sql.value("SELECT surgery_id FROM surgery WHERE status = 'COMPLETED' "
                     "ORDER BY start_time DESC LIMIT 1")
    lot = sql.value("SELECT rl.lot_id FROM recall_lot rl LIMIT 1")
    item, _ = sql.execute("INSERT INTO implant_item (lot_id, serial_number) VALUES (?, 'T-REC')",
                          (lot,))
    assert "recalled lot" in text(surgeon.post(f"/surgeries/{done}/implants", item_id=str(item)))
    old, _ = sql.execute("INSERT INTO lot (product_id, lot_number, manufacture_date, expiry_date, "
                         "received_date) VALUES (1, 'T-OLD', '2020-01-01', '2021-01-01', "
                         "'2020-02-01')")
    item2, _ = sql.execute("INSERT INTO implant_item (lot_id, serial_number) VALUES (?, 'T-EXP')",
                           (old,))
    assert "expires on" in text(surgeon.post(f"/surgeries/{done}/implants", item_id=str(item2)))
    found = surgeon.get("/lookup/usable-items?q=T-").get_json()
    assert found == []
    sql.execute("DELETE FROM implant_item WHERE item_id IN (?, ?)", (item, item2))


# ------------------------------------------------------------ stock and recalls

def test_recall_from_receipt_to_quarantine(clerk, quality, admin, sql):
    lot = sql.one("SELECT l.lot_id, p.vendor_id FROM lot l JOIN product p "
                  "ON p.product_id = l.product_id WHERE NOT EXISTS (SELECT 1 FROM recall_lot rl "
                  "WHERE rl.lot_id = l.lot_id) AND l.expiry_date > CURDATE() LIMIT 1")
    page = clerk.post(f"/data/lots/{lot['lot_id']}/receive", serials="T-1 T-2\nT-3, T-1")
    assert "3 items added to stock" in text(page)
    assert "No item was added" in text(clerk.post(f"/data/lots/{lot['lot_id']}/receive",
                                                  serials="T-9 T-2"))
    assert sql.value("SELECT COUNT(*) FROM implant_item WHERE serial_number = 'T-9'") == 0

    form = {"vendor_id": str(lot["vendor_id"]), "reference_no": "T-RECALL", "title": "Test recall",
            "reason": "Test", "recall_class": "I", "issued_date": TODAY.isoformat(),
            "lot_id": str(lot["lot_id"])}
    other = sql.value("SELECT vendor_id FROM vendor WHERE vendor_id <> ? LIMIT 1",
                      (lot["vendor_id"],))
    assert "recalling vendor" in text(quality.post("/recalls/new", **{**form, "vendor_id": str(other)}))
    assert "at least one affected lot" in text(quality.post("/recalls/new", **{**form, "lot_id": ""}))
    assert "recall was saved" in text(quality.post("/recalls/new", **form))
    recall = sql.value("SELECT recall_id FROM recall WHERE reference_no = 'T-RECALL'")
    assert "recall was saved" in text(quality.post(f"/recalls/{recall}/edit",
                                                   **{**form, "title": "Test recall, edited"}))
    assert sql.value("SELECT title FROM recall WHERE recall_id = ?", (recall,)) == "Test recall, edited"
    assert sql.value("SELECT COUNT(*) FROM recall_lot WHERE recall_id = ?", (recall,)) == 1
    assert quality.post(f"/recalls/{recall}/quarantine").status_code == 403
    assert "moved to quarantine" in text(clerk.post(f"/recalls/{recall}/quarantine"))
    assert sql.value("SELECT COUNT(*) FROM implant_item WHERE lot_id = ? "
                     "AND status = 'IN_STOCK'", (lot["lot_id"],)) == 0

    item = sql.value("SELECT item_id FROM implant_item WHERE serial_number = 'T-1'")
    move = f"/stock/items/{item}/move"
    assert "must stay in quarantine" in text(clerk.post(move, status="IN_STOCK"))
    assert "recall was closed" in text(quality.post(f"/recalls/{recall}/close"))
    assert "was discarded" in text(clerk.post(move, status="DISCARDED"))
    assert "changed in the meantime" in text(clerk.post(move, status="IN_STOCK"))
    assert "cannot be set" in text(clerk.post(move, status="IMPLANTED"))


def test_implanted_item_is_locked(admin, sql):
    item = sql.value("SELECT item_id FROM implant_item WHERE status = 'IMPLANTED' LIMIT 1")
    assert "belongs to a surgery" in text(admin.post(f"/data/items/{item}/delete"))
    assert sql.value("SELECT COUNT(*) FROM implant_item WHERE item_id = ?", (item,)) == 1


# ------------------------------------------------------------ reports

def test_reports_match_the_tables(admin, sql):
    import csv
    import io
    span = "from=2025-01-01&to=2026-12-31"

    def rows(name):
        body = admin.get(f"/analytics/{name}.csv?{span}").get_data(as_text=True)
        return list(csv.DictReader(io.StringIO(body.lstrip("\ufeff"))))

    done = sql.value("SELECT COUNT(*) FROM surgery WHERE status = 'COMPLETED' "
                     "AND start_time >= '2025-01-01' AND start_time < '2027-01-01'")
    assert sum(int(r["Surgeries"]) for r in rows("monthly")) == done
    assert sum(int(r["Surgeries"]) for r in rows("annual")) == done
    used = sql.value("SELECT COUNT(*) FROM implant_item WHERE surgery_id IS NOT NULL")
    assert sum(int(r["Implanted"]) for r in rows("usage")) == used
    days = rows("daily")
    assert len(days) == 90
    last_week = [int(r["Surgeries"]) for r in days[-7:]]
    assert float(days[-1]["7-day average"]) == round(sum(last_week) / 7, 2)
    assert int(days[-1]["Running total"]) == sum(int(r["Surgeries"]) for r in days)


def test_empty_period(admin):
    page = admin.get("/analytics?from=2001-01-01&to=2001-02-01&department=2")
    assert page.status_code == 200 and "No data in this period" in text(page)


def test_audit_shows_changes(quality, sql):
    sql.execute("INSERT INTO audit_log (table_name, record_id, action, db_user, app_user_id, "
                "old_data, new_data) VALUES ('surgery', 5, 'UPDATE', 'x@y', 1, "
                "'{\"status\": \"SCHEDULED\", \"or_id\": 1}', "
                "'{\"status\": \"COMPLETED\", \"or_id\": 1}')")
    page = text(quality.get("/audit?table=surgery&record=5"))
    assert "SCHEDULED → COMPLETED" in page and "or_id" not in page
