USE implant_tracking_perf;

-- 1. Operating room double booking

WITH room_schedule AS (
    SELECT
        surgery_id,
        or_id,
        start_time,
        LAG(end_time) OVER (
            PARTITION BY or_id
            ORDER BY start_time, surgery_id
        ) AS previous_end
    FROM surgery
    WHERE status <> 'CANCELLED'
)
SELECT 'Operating room double booking' AS validation_rule,
       COUNT(*) AS violations
FROM room_schedule
WHERE start_time < previous_end;


-- 2. Staff double booking

WITH staff_schedule AS (
    SELECT
        st.staff_id,
        s.surgery_id,
        s.start_time,
        LAG(s.end_time) OVER (
            PARTITION BY st.staff_id
            ORDER BY s.start_time, s.surgery_id
        ) AS previous_end
    FROM surgery_team st
    JOIN surgery s
        ON st.surgery_id = s.surgery_id
    WHERE s.status <> 'CANCELLED'
)
SELECT 'Staff double booking' AS validation_rule,
       COUNT(*) AS violations
FROM staff_schedule
WHERE start_time < previous_end;


-- 3. Expired implants

SELECT 'Expired implants' AS validation_rule,
       COUNT(*) AS violations
FROM implant_item i
JOIN lot l ON i.lot_id = l.lot_id
JOIN surgery s ON i.surgery_id = s.surgery_id
WHERE l.expiry_date <= DATE(s.start_time);


-- 4. Implantation before receipt

SELECT 'Implants used before receipt' AS validation_rule,
       COUNT(*) AS violations
FROM implant_item i
JOIN lot l ON i.lot_id = l.lot_id
JOIN surgery s ON i.surgery_id = s.surgery_id
WHERE l.received_date > DATE(s.start_time);


-- 5. Implantation after recall

SELECT 'Recalled implants used' AS validation_rule,
       COUNT(DISTINCT i.item_id) AS violations
FROM recall_lot rl
JOIN recall r ON rl.recall_id = r.recall_id
JOIN implant_item i ON rl.lot_id = i.lot_id
JOIN surgery s ON i.surgery_id = s.surgery_id
WHERE r.issued_date <= DATE(s.start_time);


-- 6. Invalid surgery status

SELECT 'Implants in invalid surgeries' AS validation_rule,
       COUNT(*) AS violations
FROM implant_item i
JOIN surgery s ON i.surgery_id = s.surgery_id
WHERE s.status NOT IN ('COMPLETED', 'IN_PROGRESS');


-- 7. Follow-up before surgery

SELECT 'Invalid follow-up dates' AS validation_rule,
       COUNT(*) AS violations
FROM follow_up f
JOIN surgery s ON f.surgery_id = s.surgery_id
WHERE f.visit_date < DATE(s.start_time);


-- 8. Missing lead surgeon

SELECT 'Surgeries without lead surgeon' AS validation_rule,
       COUNT(*) AS violations
FROM surgery s
LEFT JOIN surgery_team st
    ON s.surgery_id = st.surgery_id
    AND st.team_role = 'LEAD_SURGEON'
WHERE st.surgery_id IS NULL;


-- 9. Inconsistent follow-up implants

SELECT 'Inconsistent follow-up implants' AS validation_rule,
       COUNT(*) AS violations
FROM follow_up_item fi
JOIN follow_up f ON fi.follow_up_id = f.follow_up_id
JOIN implant_item i ON fi.item_id = i.item_id
WHERE NOT (f.surgery_id <=> i.surgery_id);


-- 10. Recall vendor mismatch

SELECT 'Recall vendor mismatches' AS validation_rule,
       COUNT(*) AS violations
FROM recall_lot rl
JOIN recall r ON rl.recall_id = r.recall_id
JOIN lot l ON rl.lot_id = l.lot_id
JOIN product p ON l.product_id = p.product_id
WHERE r.vendor_id <> p.vendor_id;


-- 11. Future birth dates

SELECT 'Future patient birth dates' AS validation_rule,
       COUNT(*) AS violations
FROM patient
WHERE date_of_birth > CURDATE();


-- 12. Self-supervised staff

SELECT 'Staff supervising themselves' AS validation_rule,
       COUNT(*) AS violations
FROM staff
WHERE staff_id = supervisor_id;