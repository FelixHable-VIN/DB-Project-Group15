USE implant_tracking;
START TRANSACTION;
-- fixtures: product 1 lot with closed recall + IN_STOCK item; expired lot with IN_STOCK item; lot expiring exactly today and today+90
INSERT INTO lot (lot_id, product_id, lot_number, manufacture_date, expiry_date, received_date) VALUES
 (901, 1, 'T-CLOSED', '2024-01-01', CURDATE() + INTERVAL 30 DAY, '2024-02-01'),
 (902, 1, 'T-EXPIRED', '2020-01-01', CURDATE() - INTERVAL 1 DAY, '2020-02-01'),
 (903, 1, 'T-TODAY', '2021-01-01', CURDATE(), '2021-02-01'),
 (904, 1, 'T-90', '2021-01-01', CURDATE() + INTERVAL 90 DAY, '2021-02-01'),
 (905, 1, 'T-91', '2021-01-01', CURDATE() + INTERVAL 91 DAY, '2021-02-01');
INSERT INTO implant_item (item_id, lot_id, serial_number, status) VALUES
 (9001,901,'T1','IN_STOCK'),(9002,902,'T2','IN_STOCK'),(9003,903,'T3','IN_STOCK'),(9004,904,'T4','IN_STOCK'),(9005,905,'T5','IN_STOCK');
INSERT INTO recall (recall_id, vendor_id, reference_no, title, reason, recall_class, issued_date, status, closed_date)
 VALUES (901, 1, 'T-REF', 't', 't', 'III', '2024-06-01', 'CLOSED', '2024-07-01');
INSERT INTO recall_lot VALUES (901, 901);
SELECT 'item_state', item_id, is_expired, is_recalled, in_open_recall, usability FROM v_implant_item_state WHERE item_id BETWEEN 9001 AND 9005;
SELECT 'expiring', lot_number, days_left, items_in_stock FROM v_stock_expiring_90d WHERE lot_id >= 901;
-- recall impact: closed recall without implanted items -> no rows; surgery without follow-up -> NULL last_follow_up
SELECT 'impact_closed_recall_rows', COUNT(*) FROM v_recall_impact WHERE recall_id=901;
SELECT 'impact_no_followup', COUNT(*) FROM v_recall_impact WHERE last_follow_up IS NULL;
-- cancelled surgery excluded in utilisation; midnight-crossing surgery
INSERT INTO surgery (surgery_id, patient_id, or_id, department_id, procedure_name, status, start_time, end_time)
 VALUES (9901, 1, 7, 1, 'T cancelled', 'CANCELLED', '2030-01-01 08:00', '2030-01-01 10:00'),
        (9902, 1, 7, 1, 'T night', 'COMPLETED', '2030-12-31 22:00', '2031-01-01 02:00');
SELECT 'util', op_date, surgeries, booked_minutes FROM v_or_utilization_daily WHERE op_date >= '2030-01-01';
-- year change in monthly stats
SELECT 'monthly', yr, mon, surgeries, surgeries_ytd, change_vs_prev_month FROM v_department_monthly_stats WHERE department_id=1 AND (yr,mon) IN ((2026,12),(2026,11),(2030,12));
SELECT 'monthly_jan2025', yr, mon, surgeries_ytd, change_vs_prev_month FROM v_department_monthly_stats WHERE department_id=1 ORDER BY yr, mon LIMIT 1;
SELECT 'monthly_yearchange', yr, mon, surgeries, surgeries_ytd FROM v_department_monthly_stats WHERE department_id=1 AND ((yr=2025 AND mon=12) OR (yr=2026 AND mon=1));
-- complication rate: product without implanted items absent; non-device complication not counted
SELECT 'crate_products', COUNT(*) FROM v_complication_rate_product;
ROLLBACK;
