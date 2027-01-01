USE implant_tracking_perf;

-- Q1: Department monthly surgery statistics

EXPLAIN ANALYZE
SELECT COUNT(*) AS completed_surgeries
FROM surgery
WHERE department_id = 1
  AND status = 'COMPLETED'
  AND start_time >= '2030-06-01'
  AND start_time < '2030-07-01';


-- Q2: Severe complication reporting

EXPLAIN ANALYZE
SELECT COUNT(*) AS severe_complications
FROM follow_up
WHERE severity = 'SEVERE'
  AND visit_date >= '2030-01-01'
  AND visit_date < '2031-01-01';


-- Q3: Recall impact and latest follow-up

EXPLAIN ANALYZE
SELECT
    i.item_id,
    i.surgery_id,
    (
        SELECT f.visit_date
        FROM follow_up f
        WHERE f.surgery_id = i.surgery_id
        ORDER BY f.visit_date DESC,
                 f.follow_up_id DESC
        LIMIT 1
    ) AS last_follow_up
FROM recall_lot rl
JOIN implant_item i
    ON rl.lot_id = i.lot_id
WHERE rl.recall_id = 100000
  AND i.surgery_id IS NOT NULL;


-- Q4: Recent implant audit history

SET @audit_date = (
    SELECT DATE(MAX(changed_at))
    FROM audit_log
);

EXPLAIN ANALYZE
SELECT
    audit_id,
    changed_at,
    record_id,
    action
FROM audit_log
WHERE table_name = 'implant_item'
  AND action = 'INSERT'
  AND changed_at >= @audit_date
  AND changed_at < @audit_date + INTERVAL 1 DAY
ORDER BY changed_at DESC, audit_id DESC
LIMIT 100;