# 🏥 Surgical Implant Traceability & OR Management System

COMP3030 Databases and Database Systems · VinUniversity · Fall 2026 · Group 15

## 📄 Brief Description

Hospitals often document implants incompletely. When a vendor issues a recall for a production lot, staff cannot quickly answer basic safety questions: Which patients received a device from this lot? Who implanted it? How are those patients doing now?

This system records every implant at lot and serial-number level, from the vendor through hospital stock to the surgery, the surgical team and the patient's follow-up outcome. Database constraints and triggers make incomplete or unsafe documentation (for example, implanting an expired or recalled device) impossible, and a recall becomes a single query that lists every affected patient, surgeon and department.

## 🎯 Requirements

### Functional Requirements

- **Entity management:** add, edit, delete and search patients, staff, departments, operating rooms, vendors, products, lots and implant items, with filtering and sorting.
- **Surgery registration:** record a surgery with its patient, operating room, surgical team (with roles) and implanted items in one transaction.
- **Stock tracking:** see which implant items are in stock, which are implanted, and which expire soon.
- **Recall management:** register a vendor recall for one or more lots and list all affected patients, surgeons, departments and their follow-up status.
- **Follow-up documentation:** record post-operative follow-ups and complications per surgery.
- **Analytics and reporting:** daily, monthly and annual statistics (surgeries per department, operating room utilization, implant usage, complication rate per product and vendor), shown as tables and charts.
- **Authentication and access control:** login with role-based views; an admin manages user accounts and roles.
- **Audit trail:** every change to surgeries and implant items is logged automatically.

### Non-functional Requirements

- **Data integrity:** primary and foreign keys, NOT NULL, UNIQUE and CHECK constraints, plus validation triggers.
- **Security:** least-privilege MySQL accounts per role, encryption of sensitive fields, prepared statements against SQL injection.
- **Performance:** key queries remain fast on about 50,000 synthetic surgeries; improvements documented with execution plans and timings before and after tuning.
- **Usability:** a simple web interface usable by clinical and stock staff without SQL knowledge.
- **Reproducibility:** schema, sample data and application can be rebuilt from scratch using the scripts in this repository.

## 🧱 Planned Core Entities

| Entity | Description |
|---|---|
| Department | Hospital department (e.g. orthopedics, cardiology) |
| Staff | Surgeons, assistants, anaesthetists, nurses; each belongs to a department and may have a supervisor |
| Patient | Patient master data; national ID stored encrypted |
| OperatingRoom | Operating rooms available for surgeries |
| Surgery | A surgical procedure for one patient in one operating room, with start and end time |
| SurgeryTeam | Associative entity: staff members on a surgery and their role |
| Vendor | Implant manufacturer or supplier |
| Product | Implant type from a vendor (e.g. hip stem, pacemaker) |
| Lot | Production lot of a product, with manufacturing and expiry date |
| ImplantItem | Single physical implant (serial number) from a lot; linked to a surgery once implanted |
| FollowUp | Post-operative check with complication type and severity |
| ComplicationType | Lookup table of complication types (device-related or not) |
| FollowUpItem | Associative entity: implants a follow-up refers to |
| Recall | Vendor recall or safety notice |
| RecallLot | Associative entity: lots affected by a recall |
| AppUser | Web application login, optionally linked to a staff member, with a role |
| AuditLog | Automatic log of inserts, updates and deletes |

**Key relationships:** Department 1:N Staff · Staff 1:N Staff (supervisor, recursive) · Patient 1:N Surgery · OperatingRoom 1:N Surgery · Surgery M:N Staff (via SurgeryTeam, with role) · Vendor 1:N Product · Product 1:N Lot · Lot 1:N ImplantItem · Surgery 1:N ImplantItem (an item is unassigned while in stock) · Surgery 1:N FollowUp · FollowUp M:N ImplantItem (via FollowUpItem) · ComplicationType 1:N FollowUp · Recall M:N Lot (via RecallLot) · Staff 0..1:0..1 AppUser (an admin or stock account may have no staff record)

### Planned Database Objects

- **Triggers:** block implanting an expired item or an item from a recalled lot; block double booking of an operating room; write audit log entries.
- **Stored procedures:** `register_surgery`, `update_surgery`, `recall_impact(recall_id)`.
- **Views:** recall impact, stock expiring within 90 days, complication rate per product and vendor.
- **Analytics:** GROUP BY and window functions for daily, monthly and annual statistics and rankings.
- **Performance:** indexes on lot, expiry date and surgery date; AuditLog partitioned by year.
- **Security:** MySQL roles `admin`, `surgeon`, `stock_clerk`, `quality_officer`; passwords hashed with `SHA2` and salt; patient national ID encrypted with `AES_ENCRYPT`.

### Out of Scope

Purchasing and ordering, stock transfers between storage locations, billing, and detailed operating room time-slot planning.

## 🔧 Tech Stack

| Layer | Technology |
|---|---|
| Database | MySQL 8.0, MySQL Workbench |
| Backend | Python 3, Flask, mysql-connector-python (prepared statements) |
| Frontend | Jinja2 templates, Bootstrap 5, Chart.js |
| Sample data | Python script with Faker for synthetic data |
| Version control | Git, GitHub |

## 🚀 Database Setup

Requires MySQL 8.0. From the repository root:

```bash
mysql -u root -p < db/01_schema.sql        # database implant_tracking: tables, keys, constraints, indexes
mysql -u root -p < db/02_sample_data.sql   # demo data (fictional names, demo password Demo@2026)
mysql -u root -p < db/03_views.sql         # views
```

Details, checks and regeneration scripts: [db/README.md](db/README.md). Design document: [docs/v5_Design_Document_Group15.pdf](docs/v5_Design_Document_Group15.pdf).

## 🌐 Web Application

Also run `04_security.sql`, `04b_web_grants.sql`, `06` to `09`, `11` and `12` from `db/`, in this order, and create `app/.env` as described in [app/README.md](app/README.md). Then:

```bash
python -m pip install -r requirements.txt
flask --app web run
```

Open http://127.0.0.1:5000 and sign in as `admin` with `Demo@2026`. More accounts, structure and tests: [web/README.md](web/README.md).

| Folder | Content |
|---|---|
| `db/` | DDL, sample data, views, ERD (`db/erd/`), normalization notes, tools |
| `app/` | Login, MySQL accounts per role, encryption, basic pages (Flask) |
| `web/` | Web interface (Flask) and its end-to-end tests |
| `docs/` | Design document, slides and report (PDF), and the build scripts of the design document |

## 👥 Team Members and Roles

| Member | Role | Responsibilities |
|---|---|---|
| Hable Felix Lukas | Database Architect & Domain Lead | Requirements analysis, ERD, normalization to 3NF, DDL and constraints, healthcare domain input |
| Lai Duc Minh | Database Logic & Performance Engineer | Stored procedures, triggers, views, sample data generation, indexing, partitioning, EXPLAIN analysis |
| Dang Dang Minh | Backend & Security Developer | Flask application, authentication and role-based access, MySQL users and privileges, encryption, prepared statements |
| Cornu Thenard Hippolyte Bernard Marie | Frontend, Analytics & QA Developer | Web UI, CRUD pages, dashboards and charts, end-to-end testing, presentation slides |

Team members: Lai Duc Minh, Dang Dang Minh, Cornu Thenard Hippolyte Bernard Marie, Hable Felix Lukas. All members contribute to the report and the final presentation.

## 📅 Project Timeline

| Dates | Activity |
|---|---|
| Dec 15 | Team registration, topic selection, repository and README |
| Dec 16–20 | Peer review of other teams' proposals; requirements refinement |
| Dec 19–22 | ERD, normalization, DDL scripts, sample data generator |
| Dec 28 | **Deadline:** design document (ERD, DDL, task division) |
| Dec 21 – Jan 1 | Procedures, triggers, views, indexing, security setup, Flask web application |
| Dec 26 – Jan 1 | Performance testing (before/after), end-to-end testing |
| Jan 1 | **Deadline:** final submission (report PDF, code, slides PDF) |
| Jan 11 | **Final presentation** and Q&A (10–15 min demo) |
