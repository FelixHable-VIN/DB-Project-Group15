# Normalization to 3NF

Surgical Implant Traceability & OR Management · Group 15 · Author: Felix Hable (Database Architect)

## Method

For every relation we list the candidate keys and the functional dependencies (FDs) that hold in the domain, then check:

- **1NF:** every attribute is atomic, there are no repeating groups, every table has a primary key.
- **2NF:** 1NF, and no non-key attribute depends on only part of a composite candidate key.
- **3NF:** 2NF, and no non-key attribute depends transitively on a key (for every FD X → A, X is a superkey or A is part of a candidate key).

## Starting point: the unnormalized "implant form"

On paper, hospitals document an implant on one form per surgery:

`SurgeryForm(surgery_no, date, OR, patient_name, patient_dob, national_id, surgeon_names, team_roles, department, {product_name, vendor, vendor_country, catalog_no, lot_no, expiry, serial_no, site}, {followup_date, complication, severity})`

Problems: repeating groups (team, implants, follow-ups), multi-valued cells (surgeon names), and redundancy (vendor country repeated for every implant, patient data repeated for every surgery). That redundancy causes update anomalies (a vendor moves country, so many rows change), insertion anomalies (a lot cannot be recorded before it is implanted) and deletion anomalies (deleting the last surgery that used a lot loses the lot's expiry date, which a recall later needs).

## Decomposition steps

| Step | Problem removed | Result |
|---|---|---|
| 1NF | Repeating groups: team members, implants, follow-ups | Separate rows: `surgery_team`, `implant_item`, `follow_up` |
| 2NF | In `surgery_team(surgery_id, staff_id, role, staff_name, staff_dept)`, staff_name and staff_dept depend only on staff_id | `staff` table; `surgery_team` keeps only the role, which needs the full key |
| 2NF | In `recall_lot(recall_id, lot_id, title, issued_date, expiry)`, title depends only on recall_id and expiry only on lot_id | `recall` and `lot` tables; `recall_lot` is a pure associative table |
| 3NF | item → lot_no → (product, expiry, mfg date) | `lot` table |
| 3NF | lot → product → (vendor, catalog_no, category, risk class) | `product` table |
| 3NF | product → vendor → (vendor_country, contact) | `vendor` table |
| 3NF | surgery → patient → (name, dob, national_id) | `patient` table |
| 3NF | staff → department → (department name, building) | `department` table |
| 3NF | follow_up → complication_code → (complication name, device-related flag) | `complication_type` lookup table |
| 3NF | follow_up → item_id → surgery_id (an item is implanted in exactly one surgery) | item references moved to `follow_up_item`; `follow_up` keeps only surgery_id |

## Final relations: keys and FDs

| Relation | Candidate keys (PK first) | Non-trivial FDs | 3NF |
|---|---|---|---|
| department | department_id; code; name | department_id → code, name, building, phone_ext | yes |
| staff | staff_id; license_no; email | staff_id → department_id, supervisor_id, names, staff_type, phone, hire_date, is_active | yes |
| operating_room | or_id; room_code | or_id → department_id, floor_no, is_hybrid, is_active | yes |
| patient | patient_id; mrn; national_id_hash | patient_id → all other attributes | yes |
| vendor | vendor_id; name | vendor_id → country, contact_email, phone | yes |
| product | product_id; (vendor_id, catalog_no); gtin (when not NULL) | product_id → vendor_id, catalog_no, gtin, name, category, risk_class | yes |
| lot | lot_id; (product_id, lot_number) | lot_id → product_id, lot_number, manufacture_date, expiry_date, received_date | yes |
| surgery | surgery_id | surgery_id → patient_id, or_id, department_id, procedure, urgency, status, start/end time, notes, created_at | yes |
| surgery_team | (surgery_id, staff_id) | (surgery_id, staff_id) → team_role | yes (BCNF) |
| implant_item | item_id; (lot_id, serial_number) | item_id → lot_id, serial_number, status, surgery_id, implant_site | yes |
| complication_type | complication_type_id; code; name | id → code, name, is_device_related | yes |
| follow_up | follow_up_id | follow_up_id → surgery_id, recorded_by, visit_date, complication_type_id, severity, revision_required, notes | yes |
| follow_up_item | (follow_up_id, item_id) | none besides the key (all-key relation) | yes (BCNF) |
| recall | recall_id; (vendor_id, reference_no) | recall_id → vendor_id, reference_no, title, reason, class, issued_date, closed_date | yes |
| recall_lot | (recall_id, lot_id) | none besides the key (all-key relation) | yes (BCNF) |
| app_user | user_id; username; staff_id (when not NULL) | user_id → password_hash, password_salt, app_role, staff_id, is_active, timestamps | yes |
| audit_log | audit_id (logical key); physical PK (audit_id, changed_at), see note 6 | audit_id → changed_at, table_name, record_id, action, db_user, app_user_id, old_data, new_data | yes |

## Design decisions that keep the schema in 3NF

1. **No derived or stored state.** Expiry status, recall status of an item, the open/closed state of a recall, patient age, surgery duration and the full UDI string are *not* stored. They follow from `lot.expiry_date`, `recall_lot`, `recall.closed_date` (NULL = open), `date_of_birth`, `start_time/end_time` and product GTIN + lot number + serial number. A first draft had a `recall.status` column that a CHECK tied to `closed_date`; that made closed_date → status a transitive dependency, so the column was removed. Storing them would create transitive dependencies (item → lot → expiry). Views compute them instead.
2. **`surgery.department_id` is not redundant.** It is the responsible department of the surgery. It cannot be derived from the operating room (shared rooms, `department_id` NULL) or from the lead surgeon (surgeons can operate for another department), so there is no FD that makes it transitive.
3. **Implant references of a follow-up in their own table.** A first draft stored `item_id` directly in `follow_up`. Because an item is implanted in exactly one surgery, item_id → surgery_id would then hold inside `follow_up`, a transitive dependency (follow_up_id → item_id → surgery_id) that violates 3NF. The final design moves the reference to the all-key table `follow_up_item(follow_up_id, item_id)`. This also allows one follow-up to concern several implants (e.g. stem and cup of the same hip). The cross-table rule "the item was implanted in the surgery of this follow-up" is enforced by triggers in `01_schema.sql`: `trg_fui_same_surgery_ins/upd` check new references, and `trg_fu_keep_surgery` / `trg_item_keep_surgery` block changing the surgery of a follow-up or of an item once a reference exists, so the rule cannot be broken afterwards either.
4. **Encrypted national ID.** `national_id_enc` and `national_id_iv` are the encrypted value and its per-row IV; `national_id_hash` is a keyed hash (pepper) used as candidate key for uniqueness and exact lookup. All three describe the same attribute and depend only on patient_id, so 3NF holds.
5. **One lead surgeon per surgery without an extra column.** The rule is enforced by a functional unique index on `IF(team_role = 'LEAD_SURGEON', surgery_id, NULL)`. A functional index adds no attribute to the relation, so `surgery_team` stays in BCNF.
6. **`audit_log` key.** Logically, `audit_id` alone is the candidate key and determines all other attributes, so the relation is in 3NF (even BCNF). The physical primary key `(audit_id, changed_at)` exists only because MySQL requires the partitioning column in every unique key of a partitioned table; it is a superkey, not the logical key, so it creates no partial dependency.
7. **Lookup table instead of free text** for complications, so that statistics per complication type are reliable and names are stored once.

## Rules that MySQL CHECK constraints cannot express (to be implemented as triggers)

MySQL CHECK constraints are evaluated per row, must be deterministic (no `CURDATE()`), and may not use columns that have a foreign key with `CASCADE`/`SET NULL`. These rules therefore go to triggers (Database Logic role):

| Rule | Table / event |
|---|---|
| Item may only be implanted if `lot.expiry_date` > surgery date | `implant_item` BEFORE UPDATE/INSERT |
| Item from a lot in a recall may not be implanted after `recall.issued_date` | `implant_item` BEFORE UPDATE/INSERT |
| Only items of surgeries with status COMPLETED/IN_PROGRESS can be implanted | `implant_item` BEFORE INSERT/UPDATE |
| No overlapping surgeries in the same operating room (status <> CANCELLED) | `surgery` BEFORE INSERT/UPDATE |
| Follow-up `visit_date` >= surgery date | `follow_up` BEFORE INSERT/UPDATE |
| Recalled lot must belong to a product of the recalling vendor | `recall_lot` BEFORE INSERT/UPDATE |
| `date_of_birth` <= today; supervisor_id <> staff_id | `patient`, `staff` BEFORE INSERT/UPDATE |
| An implanted item keeps its surgery; its status may only change from IMPLANTED to EXPLANTED, never back to IN_STOCK | `implant_item` BEFORE UPDATE |
| Audit log rows for every change to `surgery` and `implant_item` | AFTER INSERT/UPDATE/DELETE |

The consistency triggers for `follow_up_item` (`trg_fui_same_surgery_ins`, `trg_fui_same_surgery_upd`, `trg_fu_keep_surgery`, `trg_item_keep_surgery`) already exist in `01_schema.sql`. MySQL 8 allows several triggers per table and event, so the validation triggers of Activity 2 can be added next to them (order with `FOLLOWS`/`PRECEDES` if needed).
