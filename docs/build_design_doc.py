#!/usr/bin/env python3
"""Build docs/<version>_Design_Document_Group15.pdf from the db/ sources.
Usage: python3 build_design_doc.py <db_dir> <out_dir> [version, e.g. v2]
Needs: weasyprint, markdown, matplotlib (pip install weasyprint markdown matplotlib)
"""
import sys, os, re, html, subprocess, markdown
db, out = sys.argv[1], sys.argv[2]
VERSION = sys.argv[3] if len(sys.argv) > 3 else "v5"     # bump for every version sent out
PDF_NAME = f"{VERSION}_Design_Document_Group15.pdf"
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(out, exist_ok=True)
subprocess.run([sys.executable, os.path.join(here, "gantt.py"), os.path.join(out, "gantt.png")], check=True)
rd = lambda p: open(os.path.join(db, p), encoding="utf-8").read()
schema, views = rd("01_schema.sql"), rd("03_views.sql")
norm = rd("normalization.md")
norm = norm.split("## Method", 1)[1]            # drop title block
norm_html = markdown.markdown("## Method" + norm, extensions=["tables"])
norm_html = re.sub(r"<h2>", "<h3>", norm_html).replace("</h2>", "</h3>")
md = lambda t: markdown.markdown(t, extensions=["tables", "fenced_code"])
code = lambda t: f'<pre class="code">{html.escape(t)}</pre>'
erd = "file://" + os.path.abspath(os.path.join(db, "erd", "erd.svg"))
gantt = "file://" + os.path.abspath(os.path.join(out, "gantt.png"))
REPO = "https://github.com/FelixHable-VIN/DB-Project-Group15"

body = f"""
<section class="title">
  <p class="course">COMP3030 Databases and Database Systems · VinUniversity · Fall 2026</p>
  <h1>Surgical Implant Traceability &amp; OR Management System</h1>
  <p class="subtitle">Design Document: Conceptual, Logical and Physical Design, Task Division</p>
  <p class="group">Group 15</p>
  <table class="members">
    <tr><th>Member</th><th>Role</th><th>GitHub</th></tr>
    <tr><td>Hable Felix Lukas</td><td>Database Architect &amp; Domain Lead</td><td>FelixHable-VIN</td></tr>
    <tr><td>Lai Duc Minh</td><td>Database Logic &amp; Performance Engineer</td><td>UnknownNoob1810</td></tr>
    <tr><td>Dang Dang Minh</td><td>Backend &amp; Security Developer</td><td>minhdang345</td></tr>
    <tr><td>Cornu Thenard Hippolyte Bernard Marie</td><td>Frontend, Analytics &amp; QA Developer</td><td>hippolytect</td></tr>
  </table>
  <p class="meta">Repository: <a href="{REPO}">{REPO}</a><br>Document version: <b>{VERSION}</b> · 25 December 2026 · DBMS: MySQL 8.0</p>
</section>

<nav class="toc">
<h2>Contents</h2>
<ol>
<li>Conceptual &amp; Logical Design: requirements, ERD, normalization to 3NF</li>
<li>Physical Schema Definition: tables, constraints, views, indexes, partitioning, security</li>
<li>Task Division &amp; Project Plan</li>
<li>Supporting Documentation: design rationale, sample data loading, design verification</li>
<li>Appendix A: complete DDL (01_schema.sql)</li>
<li>Appendix B: view definitions (03_views.sql)</li>
</ol>
</nav>

<h2>1. Conceptual &amp; Logical Design</h2>
<h3>1.1 Problem statement</h3>
<p>Hospitals often document implants incompletely. When a manufacturer recalls a production lot, staff cannot quickly answer basic safety questions: which patients received a device from this lot, who implanted it, and how are those patients doing now? Our system records every implant at lot and serial-number level, from the vendor through hospital stock to the surgery, the surgical team and the patient's follow-up. Constraints and validation triggers (planned for Activity 2) are designed to make incomplete or unsafe documentation impossible (for example implanting an expired or recalled device), and a recall becomes a single query that lists every affected patient, surgeon and department.</p>

<h3>1.2 Functional requirements</h3>
{md('''| ID | Requirement |
|---|---|
| F1 | **Entity management:** add, edit, delete and search patients, staff, departments, operating rooms, vendors, products, lots and implant items, with filtering and sorting. |
| F2 | **Surgery registration:** record a surgery with patient, operating room, surgical team (with roles) and implanted items in one transaction. |
| F3 | **Stock tracking:** show which items are in stock, implanted, quarantined or expiring soon. |
| F4 | **Recall management:** register a vendor recall for one or more lots and list all affected patients, surgeons, departments and their follow-up status. |
| F5 | **Follow-up documentation:** record post-operative follow-ups and complications per surgery and per implant. |
| F6 | **Analytics and reporting:** daily, monthly and annual statistics (surgeries per department, OR utilisation, implant usage, complication rate per product and vendor) as tables and charts. |
| F7 | **Authentication and access control:** login with role-based views; an admin manages user accounts and roles. |
| F8 | **Audit trail:** every change to surgeries and implant items is logged automatically. |''')}

<h3>1.3 Non-functional requirements</h3>
{md('''| ID | Requirement | How the design supports it |
|---|---|---|
| N1 | **Data integrity** | primary key and NOT NULL columns in every table; foreign keys, UNIQUE and CHECK constraints wherever the domain requires them (the partitioned audit_log cannot have foreign keys); validation triggers for cross-table rules (section 4.1) |
| N2 | **Security** | AES-256 encryption of the national ID, salted SHA-256 password hashes, least-privilege MySQL roles, prepared statements in Flask |
| N3 | **Performance** | Key queries stay fast on about 50,000 synthetic surgeries; indexes for the main access paths, yearly partitioning of the audit log, EXPLAIN before/after tuning |
| N4 | **Usability** | Web interface for clinical and stock staff without SQL knowledge; views deliver ready-to-display result sets |
| N5 | **Reproducibility** | The schema, views and sample data are rebuilt from scratch with three scripts (section 4.2) |''')}
<p><b>Out of scope:</b> purchasing and ordering, stock transfers between storage locations, billing, detailed OR time-slot planning.</p>

<h3>1.4 Entities and relationships</h3>
<p>The model has 17 tables: 12 strong entities, 3 associative entities, 1 lookup table and the audit log.</p>
{md('''| Entity | Meaning | Key relationships |
|---|---|---|
| department | Hospital department | 1:N staff, 1:N surgery, 1:N operating_room |
| staff | Surgeon, assistant, anaesthetist or nurse | N:1 department; recursive supervisor (1:N); 0..1 app_user |
| operating_room | Operating room / cath lab | 1:N surgery |
| patient | Patient master data, national ID encrypted | 1:N surgery |
| surgery | One procedure for one patient in one room, with time slot | M:N staff via surgery_team; 1:N implant_item; 1:N follow_up |
| surgery_team | Associative: staff on a surgery with team role | at most one LEAD_SURGEON per surgery (unique index); at least one will be required by the planned `register_surgery` procedure |
| vendor | Manufacturer / supplier | 1:N product, 1:N recall |
| product | Implant type (catalogue number, GTIN, risk class) | 1:N lot |
| lot | Production lot with manufacture, expiry and receipt date | 1:N implant_item; M:N recall via recall_lot |
| implant_item | One physical device (serial number) | N:0..1 surgery (NULL while in stock) |
| follow_up | Post-operative visit, optional complication | N:1 surgery; N:0..1 complication_type; M:N implant_item via follow_up_item |
| follow_up_item | Associative: implants a follow-up refers to | |
| complication_type | Lookup of complication types | 1:N follow_up |
| recall | Field safety notice of a vendor | M:N lot via recall_lot |
| recall_lot | Associative: lots affected by a recall | |
| app_user | Web login with application role | 0..1 : 0..1 staff (admin and stock accounts may have no staff record) |
| audit_log | Change log, to be written by the planned audit triggers | none (partitioned table) |''')}

<h3>1.5 Entity-Relationship Diagram</h3>
<p>Crow's foot notation, generated directly from the implemented schema (so diagram and DDL cannot drift apart). <b>PK</b> = primary key, <b>FK</b> = foreign key, <b>UQ</b> = unique, <b>?</b> = nullable. Colours group subject areas: organisation (blue), patient (red), surgery (yellow), supply chain (green), follow-up (purple), recall (orange), system (grey). A full-resolution PNG/SVG and the Graphviz and Mermaid sources are in <code>db/erd/</code>.</p>
<div class="erdpage"><img class="erd" src="{erd}"></div>

<h3>1.6 Normalization proof up to 3NF</h3>
{norm_html}

<h2>2. Physical Schema Definition</h2>
<h3>2.1 Implementation overview</h3>
<ul>
<li>MySQL 8.0, InnoDB, <code>utf8mb4</code>. Database name <code>implant_tracking</code>. The complete DDL is in Appendix A (<code>db/01_schema.sql</code>).</li>
<li><b>Keys:</b> surrogate <code>AUTO_INCREMENT</code> primary keys for entities; natural candidate keys are kept as <code>UNIQUE</code> constraints (e.g. <code>mrn</code>, <code>license_no</code>, <code>(vendor_id, catalog_no)</code>, <code>(product_id, lot_number)</code>, <code>(lot_id, serial_number)</code>). Associative tables use composite primary keys.</li>
<li><b>Data types:</b> smallest sufficient integer types (<code>SMALLINT</code> for small master tables), <code>DATE</code> vs <code>DATETIME</code> as needed, <code>ENUM</code> for fixed domains (status, roles, risk class), <code>VARBINARY</code>/<code>BINARY</code> for ciphertext and hashes, <code>JSON</code> for audit snapshots.</li>
<li><b>Foreign keys:</b> <code>ON DELETE RESTRICT</code> by default (clinical records must not disappear), <code>CASCADE</code> only for pure dependants (<code>surgery_team</code>, <code>recall_lot</code>, <code>follow_up_item</code>), <code>SET NULL</code> for optional links (supervisor, OR department, app_user.staff).</li>
</ul>
<h3>2.2 Constraints</h3>
{md('''| Constraint | Rule |
|---|---|
| `ck_lot_expiry`, `ck_lot_received` | expiry after manufacture; receipt not before manufacture |
| `ck_surgery_time`, `ck_surgery_duration` | end after start, at most 24 h |
| `uq_one_lead_surgeon` | functional unique index on `IF(team_role='LEAD_SURGEON', surgery_id, NULL)`, so at most one lead surgeon per surgery |
| `ck_item_status_surgery` | IMPLANTED/EXPLANTED items must reference a surgery, items in stock, quarantine or discarded must not |
| `ck_fu_severity`, `ck_fu_revision` | severity NONE exactly when no complication; revision only with a complication |
| `ck_recall_closed` | closing date not before the issue date; a recall is open while `closed_date` is NULL (no separate status column, see section 1.6) |
| `ck_patient_mrn`, `ck_department_code`, `ck_vendor_country`, `ck_product_gtin`, `ck_app_user_hash` | format checks with `REGEXP` |
| `uq_patient_national_id` | uniqueness of the national ID through its keyed hash (ciphertext is not comparable) |
| `trg_fui_same_surgery_ins/upd`, `trg_fu_keep_surgery`, `trg_item_keep_surgery` | a follow-up may only reference implants of its own surgery; the surgery of a follow-up or item cannot be changed afterwards while such a reference exists (cross-table rule, therefore triggers) |''')}

<h3>2.3 Views</h3>
<p>Definitions in Appendix B (<code>db/03_views.sql</code>). Views compute derived information that is deliberately not stored (expiry and recall state), and they never expose the encrypted national ID.</p>
{md('''| View | Purpose | Intended use |
|---|---|---|
| `v_implant_item_state` | every item with lot, product, vendor, `is_expired`, `is_recalled`, `in_open_recall` and a derived `usability` (USABLE / BLOCKED_RECALL / BLOCKED_EXPIRED / current status) | stock pages, implant selection in surgery registration |
| `v_recall_impact` | per recall: affected implanted items, patient, lead surgeon, department, latest follow-up (window function `ROW_NUMBER`) | recall page, `recall_impact(recall_id)` procedure |
| `v_stock_expiring_90d` | lots that are not recalled and have items in stock that expire within 90 days | stock dashboard |
| `v_complication_rate_product` | implanted items and device-related complication rate per product and vendor | quality analytics, charts |
| `v_or_utilization_daily` | surgeries and booked minutes per OR and day, counted on the start day (share of a 10-hour OR day) | OR analytics |
| `v_department_monthly_stats` | completed surgeries and implants per department and month; `RANK()` within the month, year-to-date running total (`SUM() OVER`), change vs. the department's previous month with surgeries (`LAG`) | monthly/annual reports and charts |''')}
<p>Daily statistics come from <code>v_or_utilization_daily</code>, monthly and annual statistics from <code>v_department_monthly_stats</code>; further GROUP BY / window-function reports will be added with the web analytics (A2).</p>

<h3>2.4 Indexes</h3>
<p>InnoDB indexes every primary key, unique constraint and foreign key column automatically. These cover the recall path (<code>recall_lot.lot_id → implant_item.lot_id → surgery → patient</code>), barcode lookup by <code>(lot_id, serial_number)</code> and national-ID search by hash. Additional secondary indexes:</p>
{md('''| Index | Columns | Query it supports |
|---|---|---|
| `ix_surgery_or_time` | surgery (or_id, start_time, end_time) | overlap check of the planned double-booking trigger; OR utilisation |
| `ix_surgery_start` | surgery (start_time) | daily / monthly / annual statistics by date range |
| `ix_lot_expiry` | lot (expiry_date) | expiring-stock view; expiry validation |
| `ix_item_status` | implant_item (status) | stock lists by status |
| `ix_patient_name` | patient (last_name, first_name) | patient search in the web UI |
| `ix_fu_visit` | follow_up (visit_date) | follow-up reports by period |
| `ix_audit_record` | audit_log (table_name, record_id) | change history of one record |''')}
<p>These are the baseline. In the performance phase the team will load about 50,000 synthetic surgeries, measure the key queries with <code>EXPLAIN ANALYZE</code> and timings, and document each added or changed index with before/after results.</p>

<h3>2.5 Partitioning strategy</h3>
<ul>
<li><b><code>audit_log</code> is partitioned by year</b> (<code>PARTITION BY RANGE COLUMNS(changed_at)</code>, partitions p2024 to p2027 and pmax). It is the fastest-growing table, is almost always queried by time period, and old years can be archived or dropped with <code>ALTER TABLE ... DROP PARTITION</code> instead of slow <code>DELETE</code>s.</li>
<li>MySQL requires the partitioning column in every unique key, so the primary key is <code>(audit_id, changed_at)</code>. Partitioned InnoDB tables cannot have foreign keys; this is acceptable because the audit log will be written only by the planned audit triggers and must keep entries even after the referenced row is deleted.</li>
<li><b>Not partitioned:</b> <code>surgery</code> and <code>implant_item</code> take part in foreign keys, which partitioning would remove. With about 50,000 surgeries, indexes are sufficient.</li>
</ul>

<h3>2.6 Security design</h3>
<ul>
<li><b>Encryption of sensitive data:</b> the national ID is stored as <code>AES_ENCRYPT(nid, key, iv)</code> with <code>block_encryption_mode = 'aes-256-cbc'</code> and a random 16-byte IV per row. A keyed hash <code>SHA2(CONCAT(pepper, nid), 256)</code> provides uniqueness and exact search without decrypting all rows. The key and pepper will be passed from the Flask environment per session and are never stored in the database.</li>
<li><b>Passwords:</b> <code>app_user.password_hash = SHA2(CONCAT(salt, password), 256)</code> with an individual 32-character salt; both encryption and hashing use MySQL functions, as required by the brief. Known limitation: SHA-256 is a fast hash; outside this course a slow password hash such as bcrypt or Argon2 (computed in the application) would be preferred.</li>
<li><b>Least privilege (planned MySQL roles):</b></li>
</ul>
{md('''| MySQL role | Privileges (summary) |
|---|---|
| `admin` | all privileges on `implant_tracking`, user management |
| `surgeon` (normal clinical user) | SELECT on clinical tables and views; INSERT/UPDATE on surgery, surgery_team, follow_up, follow_up_item; EXECUTE on surgery procedures |
| `stock_clerk` (normal stock user) | SELECT/INSERT/UPDATE on vendor, product, lot, implant_item (stock states); SELECT on stock views; no patient data |
| `quality_officer` | SELECT on all views and on recall tables; INSERT/UPDATE on recall, recall_lot; SELECT on audit_log |''')}
<p>All application queries will use prepared statements (<code>mysql-connector-python</code>) to prevent SQL injection.</p>

<h2>3. Task Division &amp; Project Plan</h2>
<h3>3.1 Responsibilities</h3>
{md('''| Member | Role | Responsibilities |
|---|---|---|
| Hable Felix Lukas | Database Architect & Domain Lead | requirements analysis, ERD, normalization to 3NF, DDL and constraints, demo sample data, initial reporting views (`03_views.sql`), healthcare domain input |
| Lai Duc Minh | Database Logic & Performance Engineer | stored procedures (`register_surgery`, `update_surgery`, `recall_impact`), validation and audit triggers, further views and tuning of the existing ones, 50k bulk data generator, indexing, partitioning, EXPLAIN analysis |
| Dang Dang Minh | Backend & Security Developer | Flask application, authentication and role-based access, MySQL users and privileges, encryption in the application, prepared statements |
| Cornu Thenard Hippolyte Bernard Marie | Frontend, Analytics & QA Developer | web UI, CRUD pages, dashboards and charts, end-to-end testing, presentation slides |''')}
<p>All members contribute to the final report and the presentation.</p>

<h3>3.2 Timeline</h3>
{md('''| Activity (as defined in the project brief) | Tasks and owners | Deliverable / date |
|---|---|---|
| A1 Conceptual & Logical Design | requirements (all); ERD, 3NF, tables, keys, indexes, DDL (Felix); this document (all) | topic + repository 15.12; design document 25.12 |
| A2 Physical Implementation | deploy schema, demo data and the initial reporting views (Felix); procedures, triggers, further views, indexing, partitioning (Lai); MySQL users, privileges, encryption, Flask backend (Dang); web UI, CRUD, dashboards (Hippolyte) | final submission 27.12 |
| A3 Verification & Validation | constraint and referential-integrity tests (Felix); end-to-end tests of all functions (Hippolyte) | final submission 27.12 |
| A4 Performance Testing | 50,000-surgery bulk data, query optimisation, EXPLAIN / timings before and after (Lai) | final submission 27.12 |
| A5 Final Presentation | report and slides (all, coordinated by Hippolyte); 10–15 min demo of CRUD, reporting and admin functions; incorporate peer feedback | slides + report 27.12; presentation 28.12 |''')}
<img class="gantt" src="{gantt}">

<h2>4. Supporting Documentation</h2>
<h3>4.1 Rationale for design decisions</h3>
{md('''- **Lot and serial-number level.** Recalls are issued per lot, and implants are tracked per serial number. The UDI consists of the device identifier (product GTIN) and production identifiers (lot, serial number, expiry/manufacture date). Modelling `product → lot → implant_item` mirrors this exactly, and the UDI does not need to be stored because every part of it is derivable.
- **Implant item linked to surgery, not to patient.** The surgery carries the patient, the team and the time. Linking the item to the surgery answers "who implanted it, when and where" without redundancy.
- **No stored derived state.** Expiry and recall state are computed in views from `lot` and `recall_lot`. A stored flag would become wrong as soon as time passes or a recall is entered.
- **Surrogate keys plus unique natural keys.** Integer surrogate keys keep foreign keys small and stable (a lot number can be corrected without cascading), while unique constraints still prevent duplicates.
- **Functional index for "one lead surgeon".** A functional unique index on `IF(team_role='LEAD_SURGEON', surgery_id, NULL)` enforces the rule declaratively without adding a column; MySQL has no partial (filtered) unique indexes.
- **`follow_up_item` instead of `follow_up.item_id`.** Keeps the schema in 3NF and allows one follow-up to concern several implants (section 1.6).
- **RESTRICT instead of CASCADE on clinical data.** Deleting a patient, surgery, lot or vendor that is still referenced by clinical records (surgeries, implants, follow-ups, recalls) is blocked; medical records have legal retention duties. Only pure dependants are deleted with their parent: team assignments, recall-lot links and follow-up item links.
- **Triggers where CHECK is not possible.** MySQL CHECK constraints cannot reference other tables or use `CURDATE()`, and cannot be combined with cascading foreign keys on the same column. The following rules will therefore be implemented as triggers in Activity 2: expired or recalled item cannot be implanted, no OR double booking, follow-up not before surgery, recalled lot belongs to the recalling vendor, date of birth not in the future, no self-supervision, an item's surgery cannot be changed once set, and audit log entries.''')}

<h3>4.2 Sample data loading approach</h3>
{md('''Two data sets serve different purposes:

1. **Demo data set (`db/02_sample_data.sql`, available now).** Generated by `db/tools/gen_sample_data.py` with a fixed random seed, so it is reproducible. All names are fictional. Contents: 6 departments, 37 staff with supervisor hierarchy, 7 operating rooms, 70 patients, 5 vendors, 13 products, 65 lots, 258 surgeries (January 2025 to January 2027, including 7 cancelled and 6 scheduled), 1,290 team assignments, 619 implant items, 579 follow-ups, 3 recalls. It contains complete demo stories: a class I pacemaker recall with 14 affected patients and recall check-ups, a class II hip cup recall with a revision surgery and quarantined stock, a closed class III recall, and stock that expires within 90 days. The generator respects every business rule (FEFO stock usage, no expired or recalled implants, no double booking of rooms or staff); `check_rules.sql` confirms this on the loaded data (section 4.3). The data therefore should also pass the validation triggers of Activity 2; this will be re-tested once those triggers exist.
2. **Performance data set (A4).** A planned Python/Faker generator will create about 50,000 surgeries with matching team, item and follow-up rows, written as multi-row `INSERT` batches inside transactions (or CSV + `LOAD DATA INFILE`) to keep loading fast.

Load order (reproducible from scratch):

```
mysql -u root -p < db/01_schema.sql        # tables, constraints, indexes
mysql -u root -p < db/02_sample_data.sql   # demo data
mysql -u root -p < db/03_views.sql         # views
```

The national IDs are encrypted during loading with a demo key that is set at the top of the script; the application will replace it with a secret from its environment.''')}

<h3>4.3 Verification of the design</h3>
{md('''The schema and data were executed on MySQL 8.0.46 and checked with two scripts in `db/tools/`:

- `check_rules.sql` tests 12 business rules on the loaded data (no OR or staff double booking, no expired or recalled implant at surgery time, no implant before goods receipt, no follow-up before surgery, every surgery has a lead surgeon, follow-up implants belong to their surgery, and more). Result: **0 violations**.
- `negative_tests.sql` contains 11 invalid statements (expiry before manufacture, second lead surgeon, implanted item without surgery, severity without complication, follow-up implant of another surgery, end before start, closing a recall without date, duplicate national ID, deleting a referenced lot, moving a follow-up with implant references to another surgery, moving a referenced implant to another surgery). Result: **all 11 rejected** by the constraints and triggers.''')}

<h2 class="appendix">Appendix A: Complete DDL (db/01_schema.sql)</h2>
{code(schema)}
<h2 class="appendix">Appendix B: View definitions (db/03_views.sql)</h2>
{code(views)}
"""

css = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm;
  @bottom-center { content: "Group 15 · Design Document {VERSION} · page " counter(page); font-size: 8pt; color: #64748b; font-family: "DejaVu Sans", sans-serif; } }
@page erd { size: A4 landscape; margin: 10mm; }
@page :first { @bottom-center { content: none; } }
body { font-family: "DejaVu Sans", sans-serif; font-size: 9.6pt; line-height: 1.42; color: #0f172a; }
h1 { font-size: 22pt; margin: 0 0 8pt; color: #0f172a; }
h2 { font-size: 15pt; color: #1e3a8a; border-bottom: 1.5pt solid #1e3a8a; padding-bottom: 2pt; margin-top: 18pt; page-break-after: avoid; }
h2:not(.first) { }
h3 { font-size: 11.5pt; color: #1e293b; margin: 13pt 0 4pt; page-break-after: avoid; }
p, li { margin: 3pt 0; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 8pt; font-size: 8.4pt; page-break-inside: auto; }
th { background: #e2e8f0; text-align: left; }
th, td { border: 0.5pt solid #cbd5e1; padding: 3pt 4pt; vertical-align: top; }
tr { page-break-inside: avoid; }
code { font-family: "DejaVu Sans Mono", monospace; font-size: 8pt; background: #f1f5f9; padding: 0 1.5pt; }
pre { font-family: "DejaVu Sans Mono", monospace; font-size: 8pt; background: #f8fafc; border: 0.5pt solid #e2e8f0; padding: 5pt; white-space: pre-wrap; }
pre code { background: none; padding: 0; }
pre.code { font-size: 6.6pt; line-height: 1.3; }
.title { page-break-after: always; padding-top: 55mm; }
.title .course { color: #475569; font-size: 10pt; }
.title .subtitle { font-size: 13pt; color: #334155; margin-bottom: 18pt; }
.title .group { font-size: 14pt; font-weight: bold; color: #1e3a8a; }
.title .members { font-size: 9.5pt; margin-top: 6pt; }
.title .meta { margin-top: 20pt; color: #475569; font-size: 9pt; }
.toc { page-break-after: always; }
.toc ol li { margin: 4pt 0; font-size: 10.5pt; }
.erdpage { page: erd; page-break-before: always; page-break-after: always; }
img.erd { width: 100%; }
img.gantt { width: 100%; margin-top: 6pt; }
h2.appendix { page-break-before: always; }
a { color: #1d4ed8; text-decoration: none; }
"""
css = css.replace("{VERSION}", VERSION)
doc = f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Design Document Group 15</title><style>{css}</style></head><body>{body}</body></html>"
open(os.path.join(out, PDF_NAME.replace(".pdf", ".html")), "w", encoding="utf-8").write(doc)
from weasyprint import HTML
HTML(string=doc, base_url=out).write_pdf(os.path.join(out, PDF_NAME))
print("written", os.path.join(out, PDF_NAME))
