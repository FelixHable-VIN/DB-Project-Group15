USE implant_tracking;
SELECT 'tables' k, COUNT(*) v FROM information_schema.tables WHERE table_schema='implant_tracking' AND table_type='BASE TABLE'
UNION ALL SELECT 'views', COUNT(*) FROM information_schema.views WHERE table_schema='implant_tracking'
UNION ALL SELECT 'dept',COUNT(*) FROM department UNION ALL SELECT 'staff',COUNT(*) FROM staff
UNION ALL SELECT 'or',COUNT(*) FROM operating_room UNION ALL SELECT 'patient',COUNT(*) FROM patient
UNION ALL SELECT 'vendor',COUNT(*) FROM vendor UNION ALL SELECT 'product',COUNT(*) FROM product
UNION ALL SELECT 'lot',COUNT(*) FROM lot UNION ALL SELECT 'surgery',COUNT(*) FROM surgery
UNION ALL SELECT 'cancelled',SUM(status='CANCELLED') FROM surgery UNION ALL SELECT 'scheduled',SUM(status='SCHEDULED') FROM surgery
UNION ALL SELECT 'team',COUNT(*) FROM surgery_team UNION ALL SELECT 'items',COUNT(*) FROM implant_item
UNION ALL SELECT 'followups',COUNT(*) FROM follow_up UNION ALL SELECT 'recalls',COUNT(*) FROM recall
UNION ALL SELECT 'ctypes',COUNT(*) FROM complication_type
UNION ALL SELECT 'staff_with_supervisor',COUNT(*) FROM staff WHERE supervisor_id IS NOT NULL
UNION ALL SELECT 'classI_pm_patients', COUNT(DISTINCT s.patient_id) FROM recall r JOIN recall_lot rl USING(recall_id) JOIN implant_item i USING(lot_id) JOIN surgery s ON s.surgery_id=i.surgery_id WHERE r.recall_class='I'
UNION ALL SELECT 'classI_recall_checkups', COUNT(*) FROM follow_up WHERE notes LIKE 'Recall check%'
UNION ALL SELECT 'classII_revision', COUNT(*) FROM surgery WHERE procedure_name LIKE 'Revision%'
UNION ALL SELECT 'classII_quarantined', COUNT(*) FROM implant_item i JOIN recall_lot rl USING(lot_id) JOIN recall r USING(recall_id) WHERE r.recall_class='II' AND i.status='QUARANTINED'
UNION ALL SELECT 'classIII_closed', COUNT(*) FROM recall WHERE recall_class='III' AND closed_date IS NOT NULL
UNION ALL SELECT 'expiring_90d_rows', COUNT(*) FROM v_stock_expiring_90d;
SELECT MIN(start_time), MAX(start_time) FROM surgery;
SELECT 'partitions', GROUP_CONCAT(partition_name ORDER BY partition_ordinal_position) FROM information_schema.partitions WHERE table_schema='implant_tracking' AND table_name='audit_log';
SELECT 'checks', GROUP_CONCAT(constraint_name ORDER BY constraint_name) FROM information_schema.check_constraints WHERE constraint_schema='implant_tracking';
SELECT 'triggers', GROUP_CONCAT(CONCAT(trigger_name,'@',event_object_table,':',action_timing,' ',event_manipulation) ORDER BY trigger_name) FROM information_schema.triggers WHERE trigger_schema='implant_tracking';
SELECT 'indexes', table_name, index_name, GROUP_CONCAT(IFNULL(column_name, expression) ORDER BY seq_in_index) cols, MAX(non_unique) nu
 FROM information_schema.statistics WHERE table_schema='implant_tracking' GROUP BY table_name, index_name ORDER BY table_name, index_name;
SELECT 'fk', rc.table_name, rc.constraint_name, rc.referenced_table_name, rc.update_rule, rc.delete_rule FROM information_schema.referential_constraints rc WHERE constraint_schema='implant_tracking' ORDER BY rc.delete_rule, rc.table_name;
-- every FK column leads an index?
SELECT 'fk_without_leading_index', k.table_name, k.column_name FROM information_schema.key_column_usage k
 WHERE k.table_schema='implant_tracking' AND k.referenced_table_name IS NOT NULL AND k.ordinal_position=1
 AND NOT EXISTS (SELECT 1 FROM information_schema.statistics s WHERE s.table_schema=k.table_schema AND s.table_name=k.table_name AND s.column_name=k.column_name AND s.seq_in_index=1);
-- views must not expose national id
SELECT 'view_nid_cols', table_name, column_name FROM information_schema.columns WHERE table_schema='implant_tracking' AND table_name LIKE 'v\_%' AND column_name LIKE 'national%';
-- password hash equivalence + decrypt
SELECT 'pw_ok', SUM(password_hash = SHA2(CONCAT(password_salt,'Demo@2026'),256)), COUNT(*) FROM app_user;
SET SESSION block_encryption_mode='aes-256-cbc'; SET @aes_key=UNHEX(SHA2('group15-demo-key-change-me',256)); SET @nid_pepper='group15-demo-pepper';
SELECT 'nid_ok', SUM(national_id_hash = UNHEX(SHA2(CONCAT(@nid_pepper, CAST(AES_DECRYPT(national_id_enc,@aes_key,national_id_iv) AS CHAR)),256))), COUNT(*) FROM patient;
SELECT 'cols', table_name, GROUP_CONCAT(CONCAT(column_name, IF(is_nullable='YES','?','')) ORDER BY ordinal_position) FROM information_schema.columns WHERE table_schema='implant_tracking' AND table_name NOT LIKE 'v\_%' GROUP BY table_name;
SELECT 'uniques', tc.table_name, tc.constraint_name, GROUP_CONCAT(k.column_name ORDER BY k.ordinal_position) FROM information_schema.table_constraints tc LEFT JOIN information_schema.key_column_usage k ON k.constraint_schema=tc.constraint_schema AND k.table_name=tc.table_name AND k.constraint_name=tc.constraint_name WHERE tc.constraint_schema='implant_tracking' AND tc.constraint_type IN ('UNIQUE','PRIMARY KEY') GROUP BY tc.table_name, tc.constraint_name ORDER BY tc.table_name;
