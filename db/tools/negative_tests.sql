-- Each of the 11 statements must FAIL (constraint demo). Run with: mysql --force < negative_tests.sql
USE implant_tracking;
INSERT INTO lot (product_id, lot_number, manufacture_date, expiry_date, received_date)
  VALUES (1, 'BAD-1', '2026-01-01', '2025-01-01', '2026-02-01');              -- ck_lot_expiry
INSERT INTO surgery_team (surgery_id, staff_id, team_role)
  SELECT 1, staff_id, 'LEAD_SURGEON' FROM staff WHERE staff_type='SURGEON'
  AND staff_id NOT IN (SELECT staff_id FROM surgery_team WHERE surgery_id=1) LIMIT 1;  -- uq_one_lead_surgeon
UPDATE implant_item SET status='IMPLANTED' WHERE status='IN_STOCK' LIMIT 1;    -- ck_item_status_surgery
INSERT INTO follow_up (surgery_id, recorded_by, visit_date, complication_type_id, severity)
  VALUES (1, 1, '2026-12-01', 1, 'NONE');                                       -- ck_fu_severity
INSERT INTO follow_up_item (follow_up_id, item_id)
  SELECT 1, item_id FROM implant_item WHERE surgery_id <> (SELECT surgery_id FROM follow_up WHERE follow_up_id=1) LIMIT 1;  -- trg_fui_same_surgery_ins
INSERT INTO surgery (patient_id, or_id, department_id, procedure_name, start_time, end_time)
  VALUES (1, 1, 1, 'Test', '2026-12-20 10:00', '2026-12-20 09:00');            -- ck_surgery_time
UPDATE recall SET closed_date = issued_date - INTERVAL 1 DAY WHERE recall_id=2;  -- ck_recall_closed
INSERT INTO patient (mrn, national_id_enc, national_id_iv, national_id_hash, first_name, last_name, date_of_birth, sex)
  SELECT 'MRN9999999', national_id_enc, national_id_iv, national_id_hash, 'Dup', 'Dup', '1980-01-01', 'M'
  FROM patient WHERE patient_id=1;                                              -- uq_patient_national_id
DELETE FROM lot WHERE lot_id=1;                                                 -- fk_item_lot (RESTRICT)
UPDATE follow_up SET surgery_id = surgery_id + 1
  WHERE follow_up_id = (SELECT MIN(follow_up_id) FROM follow_up_item);       -- trg_fu_keep_surgery
UPDATE implant_item SET surgery_id = (SELECT MAX(surgery_id) FROM surgery WHERE status='COMPLETED')
  WHERE item_id = (SELECT MIN(item_id) FROM follow_up_item);                  -- trg_item_keep_surgery
