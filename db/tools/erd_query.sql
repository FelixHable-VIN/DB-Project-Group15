SELECT 'C', table_name, column_name, column_type, is_nullable FROM information_schema.columns
 WHERE table_schema='implant_tracking' ORDER BY FIELD(table_name,'department','staff','operating_room','patient','surgery','surgery_team','vendor','product','lot','implant_item','complication_type','follow_up','follow_up_item','recall','recall_lot','app_user','audit_log'), ordinal_position;
SELECT 'K', k.table_name, k.constraint_name, tc.constraint_type, k.column_name, IFNULL(k.referenced_table_name,''), IFNULL(k.referenced_column_name,'')
 FROM information_schema.key_column_usage k JOIN information_schema.table_constraints tc
   ON tc.constraint_schema=k.constraint_schema AND tc.table_name=k.table_name AND tc.constraint_name=k.constraint_name
 WHERE k.table_schema='implant_tracking' ORDER BY k.table_name, k.constraint_name, k.ordinal_position;
