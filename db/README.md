# Database (schema, ERD, sample data)

Owner: Felix Hable · Database Architect & Domain Lead · Group 15 · MySQL 8.0 (tested on 8.0.46)

## Files

| File | Content |
|---|---|
| `01_schema.sql` | Drops and creates database `implant_tracking`: 17 tables, PK/FK, UNIQUE, CHECK, baseline indexes, partitioned `audit_log`, consistency trigger for `follow_up_item` |
| `03_views.sql` | 6 views: item state, recall impact, stock expiring in 90 days, complication rate per product, OR utilisation, monthly department statistics (window functions) |
| `02_sample_data.sql` | Realistic demo data (generated, deterministic, all names fictional) |
| `04_security.sql`, `04b_web_grants.sql` | MySQL roles and accounts, and the extra privileges for the web interface |
| `06_validation_triggers.sql`, `07_audit_triggers.sql` | 12 validation triggers and 6 audit triggers |
| `08_stored_procedures.sql` | `register_surgery`, `update_surgery`, `recall_impact` |
| `09_additional_views.sql` | 3 more views: surgery overview, recall summary, complications per vendor |
| `10_performance_indexes.sql` | Four indexes for the performance database `implant_tracking_perf` only |
| `11_application_indexes.sql` | The same four indexes for `implant_tracking` |
| `12_web_procedure_grants.sql` | Lets the web accounts call the procedures; run again after `08` |
| `erd/erd.png`, `erd/erd.svg` | ERD in crow's foot notation (generated from the live schema) |
| `erd/erd.dot`, `erd/erd.mmd` | ERD sources: Graphviz and Mermaid (Mermaid renders directly on GitHub) |
| `normalization.md` | Functional dependencies and decomposition to 3NF, list of rules that need triggers |
| `tools/gen_sample_data.py` | Generator for `02_sample_data.sql` (Python 3, no extra packages) |
| `tools/gen_erd.py`, `tools/erd_query.sql` | Regenerate the ERD after schema changes |
| `tools/check_rules.sql` | Business-rule checks on the data (all must be 0) and demo queries |
| `tools/negative_tests.sql` | 11 statements that the constraints and triggers must reject (for the report/demo) |
| `tools/prepare_performance_db.py`, `tools/gen_performance_data.py` | Generate the SQL for the performance database with 50,000 surgeries |
| `tools/benchmark_queries.sql`, `tools/performance_results.md` | Benchmark queries, and the timings before and after indexing |

## Rebuild from scratch

```bash
mysql -u root -p < 01_schema.sql
mysql -u root -p < 02_sample_data.sql
mysql -u root -p < 03_views.sql
mysql -u root -p < 04_security.sql          # change the ChangeMe passwords first
mysql -u root -p < 04b_web_grants.sql
mysql -u root -p < 06_validation_triggers.sql
mysql -u root -p < 07_audit_triggers.sql
mysql -u root -p < 08_stored_procedures.sql
mysql -u root -p < 09_additional_views.sql
mysql -u root -p < 11_application_indexes.sql
mysql -u root -p < 12_web_procedure_grants.sql
mysql -u root -p -t < tools/check_rules.sql
mysql -u root -p --force implant_tracking < tools/negative_tests.sql   # every line must print an ERROR
```

Regenerate after changes:

```bash
python3 tools/gen_sample_data.py > 02_sample_data.sql
mysql -N -B -u root -p < tools/erd_query.sql | python3 tools/gen_erd.py erd/erd
dot -Tpng -Gdpi=120 erd/erd.dot -o erd/erd.png && dot -Tsvg erd/erd.dot -o erd/erd.svg
```

## Sample data at a glance (reference date 2026-12-18)

6 departments, 37 staff (with supervisor hierarchy), 7 operating rooms, 70 patients, 5 vendors, 13 products, 65 lots, 258 surgeries (Jan 2025 to Jan 2027, incl. cancelled and scheduled), 1,290 team assignments, 619 implant items (implanted, in stock, quarantined, explanted, discarded), 579 follow-ups (36 linked to specific implants via `follow_up_item`), 12 complication types, 3 recalls, 9 app users.

Built-in demo stories:

- **Recall NP-URG-2026-11 (class I, open):** DR200 pacemaker lot, 14 implanted patients, recall check follow-ups, some with battery depletion.
- **Recall HX-FSCA-2026-03 (class II, open):** two HX cup lots; one patient dislocated and got a revision surgery, the old cup is `EXPLANTED`, remaining stock is `QUARANTINED`.
- **Recall RV-FSN-2025-07 (class III, closed):** stent labelling error.
- Stock that expires within 90 days, discarded expired stock.

App users: `admin`, one surgeon account per surgical department head, `stock.clerk`, `quality.officer`, one inactive account. Demo password for all: `Demo@2026` (hash = `SHA2(CONCAT(salt, password), 256)`).

## Interface for the other roles

**Database Logic & Performance**

- The rules at the end of `normalization.md` are enforced by the triggers in `06_validation_triggers.sql` and `07_audit_triggers.sql`. The four consistency triggers for `follow_up_item` are in `01_schema.sql`.
- Views in `03_views.sql` are the design-document versions; `09_additional_views.sql` adds three.
- Audit triggers write `CURRENT_USER()` to `db_user` and the session variable `@app_user_id` to `app_user_id`.
- `audit_log` is partitioned by year (`RANGE COLUMNS(changed_at)`); it therefore has no foreign keys and its PK is `(audit_id, changed_at)`.
- `register_surgery` inserts `surgery` + `surgery_team` rows and sets `implant_item.status='IMPLANTED', surgery_id=..., implant_site=...` in one transaction. The CHECK `ck_item_status_surgery` requires status and surgery_id to change in the same UPDATE.
- `recall_impact(recall_id)`: `recall → recall_lot → implant_item (surgery_id NOT NULL) → surgery → patient`, lead surgeon via `surgery_team.team_role='LEAD_SURGEON'`, latest `follow_up`. The view `v_recall_impact` returns the same patients for all recalls.
- Baseline indexes exist on `lot.expiry_date`, `surgery(or_id, start_time, end_time)`, `surgery.start_time`, `implant_item.status`, `follow_up.visit_date`. Four composite indexes were added after tuning on the 50k data set, see `tools/performance_results.md`.

**Backend & Security**

- Encryption per session: `SET SESSION block_encryption_mode='aes-256-cbc'; SET @aes_key = UNHEX(SHA2(<secret from env>, 256));`
  - insert: `national_id_iv = RANDOM_BYTES(16)`, `national_id_enc = AES_ENCRYPT(nid, @aes_key, iv)`, `national_id_hash = UNHEX(SHA2(CONCAT(@nid_pepper, nid), 256))`
  - search by national ID: compare the hash; decrypt only for display.
  - The demo key and pepper in `02_sample_data.sql` must be replaced by environment variables in the app.
- `app_user.app_role` matches the planned MySQL roles `admin`, `surgeon`, `stock_clerk`, `quality_officer`.

**Frontend, Analytics & QA**

- Stock states: `implant_item.status`; expiry and recall status come from `lot` and `recall_lot` (not stored on the item).
- Complication statistics per product/vendor: view `v_complication_rate_product` (`follow_up → follow_up_item → implant_item → lot → product → vendor`, only `complication_type.is_device_related = TRUE`).
- OR utilisation per day: view `v_or_utilization_daily`; stock warnings: `v_stock_expiring_90d`, `v_implant_item_state.usability`.
