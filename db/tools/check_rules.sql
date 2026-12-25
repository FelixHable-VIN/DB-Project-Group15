-- Sanity checks: every query must return 0 (except the demo queries at the end).
USE implant_tracking;
SELECT 'OR double booking' chk, COUNT(*) n FROM surgery a JOIN surgery b
  ON a.or_id=b.or_id AND a.surgery_id<b.surgery_id AND a.status<>'CANCELLED' AND b.status<>'CANCELLED'
 AND a.start_time<b.end_time AND b.start_time<a.end_time
UNION ALL SELECT 'staff double booking', COUNT(*) FROM surgery_team ta JOIN surgery a USING(surgery_id)
  JOIN surgery_team tb ON tb.staff_id=ta.staff_id AND tb.surgery_id>ta.surgery_id JOIN surgery b ON b.surgery_id=tb.surgery_id
 WHERE a.start_time<b.end_time AND b.start_time<a.end_time
UNION ALL SELECT 'implanted expired', COUNT(*) FROM implant_item i JOIN lot l USING(lot_id) JOIN surgery s USING(surgery_id)
 WHERE l.expiry_date <= DATE(s.start_time)
UNION ALL SELECT 'implanted before receipt', COUNT(*) FROM implant_item i JOIN lot l USING(lot_id) JOIN surgery s USING(surgery_id)
 WHERE l.received_date >= DATE(s.start_time)
UNION ALL SELECT 'implanted after recall', COUNT(*) FROM implant_item i JOIN recall_lot rl USING(lot_id) JOIN recall r USING(recall_id)
 JOIN surgery s ON s.surgery_id=i.surgery_id WHERE r.issued_date <= DATE(s.start_time)
UNION ALL SELECT 'follow-up before surgery', COUNT(*) FROM follow_up f JOIN surgery s USING(surgery_id) WHERE f.visit_date < DATE(s.start_time)
UNION ALL SELECT 'surgery without lead', COUNT(*) FROM surgery s WHERE NOT EXISTS
 (SELECT 1 FROM surgery_team t WHERE t.surgery_id=s.surgery_id AND t.team_role='LEAD_SURGEON')
UNION ALL SELECT 'items on non-completed surgery', COUNT(*) FROM implant_item i JOIN surgery s USING(surgery_id) WHERE s.status<>'COMPLETED'
UNION ALL SELECT 'recall lot of other vendor', COUNT(*) FROM recall_lot rl JOIN recall r USING(recall_id) JOIN lot l USING(lot_id)
 JOIN product p USING(product_id) WHERE p.vendor_id<>r.vendor_id
UNION ALL SELECT 'stock of open recall not quarantined', COUNT(*) FROM implant_item i JOIN recall_lot USING(lot_id) JOIN recall r USING(recall_id)
 WHERE r.closed_date IS NULL AND i.status='IN_STOCK'
UNION ALL SELECT 'follow-up item of other surgery', COUNT(*) FROM follow_up_item fi JOIN follow_up f USING(follow_up_id)
 JOIN implant_item i USING(item_id) WHERE NOT (i.surgery_id <=> f.surgery_id)
UNION ALL SELECT 'self-supervision', COUNT(*) FROM staff WHERE supervisor_id=staff_id;

-- Demo 1: decrypt national IDs (needs key)
SET SESSION block_encryption_mode='aes-256-cbc';
SET @aes_key = UNHEX(SHA2('group15-demo-key-change-me',256));
SELECT mrn, CAST(AES_DECRYPT(national_id_enc,@aes_key,national_id_iv) AS CHAR) national_id FROM patient LIMIT 3;
-- Demo 2: recall impact (what recall_impact(recall_id) will return)
SELECT r.reference_no, p.mrn, CONCAT(p.first_name,' ',p.last_name) patient, DATE(s.start_time) surgery_date,
       CONCAT(st.first_name,' ',st.last_name) lead_surgeon, d.code dept, i.serial_number, i.status
FROM recall r JOIN recall_lot rl USING(recall_id) JOIN implant_item i USING(lot_id)
JOIN surgery s ON s.surgery_id=i.surgery_id JOIN patient p USING(patient_id) JOIN department d ON d.department_id=s.department_id
JOIN surgery_team t ON t.surgery_id=s.surgery_id AND t.team_role='LEAD_SURGEON' JOIN staff st ON st.staff_id=t.staff_id
WHERE r.recall_id=3 ORDER BY surgery_date;
-- Demo 3: complication rate per product (device-related)
SELECT pr.name, COUNT(DISTINCT i.item_id) implanted,
       COUNT(DISTINCT CASE WHEN ct.is_device_related THEN fi.item_id END) with_device_complication
FROM implant_item i JOIN lot l USING(lot_id) JOIN product pr USING(product_id)
LEFT JOIN follow_up_item fi ON fi.item_id=i.item_id LEFT JOIN follow_up f ON f.follow_up_id=fi.follow_up_id
LEFT JOIN complication_type ct ON ct.complication_type_id=f.complication_type_id
WHERE i.surgery_id IS NOT NULL GROUP BY pr.product_id ORDER BY pr.product_id;
-- Demo 4: stock expiring within 90 days
SELECT pr.name, l.lot_number, l.expiry_date, COUNT(*) items FROM implant_item i JOIN lot l USING(lot_id) JOIN product pr USING(product_id)
WHERE i.status='IN_STOCK' AND l.expiry_date < '2026-12-18' + INTERVAL 90 DAY GROUP BY l.lot_id;
