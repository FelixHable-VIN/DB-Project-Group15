-- =====================================================================
-- Surgical Implant Traceability & OR Management System · Group 15
-- 03_views.sql : views for reporting (MySQL 8.0)
-- Run after 01_schema.sql. Views never expose national_id columns.
-- =====================================================================
USE implant_tracking;

-- 1. Every implant item with its derived state (expiry and recall status
--    are computed here instead of being stored -> 3NF).
CREATE OR REPLACE VIEW v_implant_item_state AS
SELECT i.item_id, i.serial_number, i.status, i.surgery_id, i.implant_site,
       l.lot_id, l.lot_number, l.expiry_date,
       p.product_id, p.name AS product_name, p.category, v.vendor_id, v.name AS vendor_name,
       (l.expiry_date <= CURDATE()) AS is_expired,
       EXISTS (SELECT 1 FROM recall_lot rl JOIN recall r ON r.recall_id = rl.recall_id
               WHERE rl.lot_id = l.lot_id AND r.closed_date IS NULL) AS in_open_recall,
       EXISTS (SELECT 1 FROM recall_lot rl WHERE rl.lot_id = l.lot_id) AS is_recalled,
       -- any recall (open or closed) blocks further use of the lot, same rule
       -- as the implant validation trigger
       CASE WHEN i.status <> 'IN_STOCK' THEN i.status
            WHEN EXISTS (SELECT 1 FROM recall_lot rl WHERE rl.lot_id = l.lot_id) THEN 'BLOCKED_RECALL'
            WHEN l.expiry_date <= CURDATE() THEN 'BLOCKED_EXPIRED'
            ELSE 'USABLE' END AS usability
FROM implant_item i
JOIN lot l     ON l.lot_id = i.lot_id
JOIN product p ON p.product_id = l.product_id
JOIN vendor v  ON v.vendor_id = p.vendor_id;

-- 2. Recall impact: every implanted item of a recalled lot with patient,
--    lead surgeon, department and the latest follow-up.
CREATE OR REPLACE VIEW v_recall_impact AS
SELECT r.recall_id, r.reference_no, r.recall_class, r.issued_date,
       IF(r.closed_date IS NULL, 'OPEN', 'CLOSED') AS recall_status,
       i.item_id, i.serial_number, i.status AS item_status, l.lot_number, p.name AS product_name,
       s.surgery_id, DATE(s.start_time) AS surgery_date, d.code AS department_code,
       pa.patient_id, pa.mrn, pa.first_name AS patient_first_name, pa.last_name AS patient_last_name,
       pa.phone AS patient_phone,
       st.staff_id AS lead_surgeon_id, CONCAT(st.first_name, ' ', st.last_name) AS lead_surgeon,
       lf.visit_date AS last_follow_up, lf.severity AS last_severity
FROM recall r
JOIN recall_lot rl   ON rl.recall_id = r.recall_id
JOIN lot l           ON l.lot_id = rl.lot_id
JOIN product p       ON p.product_id = l.product_id
JOIN implant_item i  ON i.lot_id = l.lot_id AND i.surgery_id IS NOT NULL
JOIN surgery s       ON s.surgery_id = i.surgery_id
JOIN department d    ON d.department_id = s.department_id
JOIN patient pa      ON pa.patient_id = s.patient_id
LEFT JOIN surgery_team t ON t.surgery_id = s.surgery_id AND t.team_role = 'LEAD_SURGEON'
LEFT JOIN staff st   ON st.staff_id = t.staff_id
LEFT JOIN (SELECT surgery_id, visit_date, severity,
                  ROW_NUMBER() OVER (PARTITION BY surgery_id ORDER BY visit_date DESC, follow_up_id DESC) AS rn
           FROM follow_up) lf ON lf.surgery_id = s.surgery_id AND lf.rn = 1;

-- 3. Stock that expires within the next 90 days (still usable today:
--    not expired and not from a recalled lot).
CREATE OR REPLACE VIEW v_stock_expiring_90d AS
SELECT v.name AS vendor_name, p.name AS product_name, l.lot_id, l.lot_number, l.expiry_date,
       DATEDIFF(l.expiry_date, CURDATE()) AS days_left, COUNT(*) AS items_in_stock
FROM implant_item i
JOIN lot l     ON l.lot_id = i.lot_id
JOIN product p ON p.product_id = l.product_id
JOIN vendor v  ON v.vendor_id = p.vendor_id
WHERE i.status = 'IN_STOCK'
  AND l.expiry_date >  CURDATE()
  AND l.expiry_date <= CURDATE() + INTERVAL 90 DAY
  AND NOT EXISTS (SELECT 1 FROM recall_lot rl WHERE rl.lot_id = l.lot_id)
GROUP BY v.name, p.name, l.lot_id, l.lot_number, l.expiry_date;

-- 4. Device-related complication rate per product and vendor.
CREATE OR REPLACE VIEW v_complication_rate_product AS
SELECT v.vendor_id, v.name AS vendor_name, p.product_id, p.name AS product_name, p.category,
       COUNT(DISTINCT i.item_id) AS items_implanted,
       COUNT(DISTINCT CASE WHEN ct.is_device_related THEN fi.item_id END) AS items_with_complication,
       ROUND(100 * COUNT(DISTINCT CASE WHEN ct.is_device_related THEN fi.item_id END)
                 / NULLIF(COUNT(DISTINCT i.item_id), 0), 2) AS complication_rate_pct
FROM product p
JOIN vendor v ON v.vendor_id = p.vendor_id
JOIN lot l    ON l.product_id = p.product_id
JOIN implant_item i ON i.lot_id = l.lot_id AND i.surgery_id IS NOT NULL
LEFT JOIN follow_up_item fi    ON fi.item_id = i.item_id
LEFT JOIN follow_up f          ON f.follow_up_id = fi.follow_up_id
LEFT JOIN complication_type ct ON ct.complication_type_id = f.complication_type_id
GROUP BY v.vendor_id, v.name, p.product_id, p.name, p.category;

-- 5. Daily operating room utilisation (booked minutes of a 10-hour OR day).
CREATE OR REPLACE VIEW v_or_utilization_daily AS
SELECT o.or_id, o.room_code, DATE(s.start_time) AS op_date,
       COUNT(*) AS surgeries,
       SUM(TIMESTAMPDIFF(MINUTE, s.start_time, s.end_time)) AS booked_minutes,
       ROUND(100 * SUM(TIMESTAMPDIFF(MINUTE, s.start_time, s.end_time)) / 600, 1) AS utilization_pct
FROM surgery s
JOIN operating_room o ON o.or_id = s.or_id
WHERE s.status <> 'CANCELLED'
GROUP BY o.or_id, o.room_code, DATE(s.start_time);

-- 6. Monthly statistics per department with window functions:
--    rank of the department within the month, running total per year and
--    change vs. the previous month in which the department operated.
CREATE OR REPLACE VIEW v_department_monthly_stats AS
SELECT m.department_id, d.code AS department_code, m.yr, m.mon, m.surgeries, m.implants,
       RANK() OVER (PARTITION BY m.yr, m.mon ORDER BY m.surgeries DESC) AS rank_in_month,
       SUM(m.surgeries) OVER (PARTITION BY m.department_id, m.yr ORDER BY m.mon
                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS surgeries_ytd,
       m.surgeries - LAG(m.surgeries) OVER (PARTITION BY m.department_id ORDER BY m.yr, m.mon) AS change_vs_prev_month
FROM (SELECT s.department_id, YEAR(s.start_time) AS yr, MONTH(s.start_time) AS mon,
             COUNT(*) AS surgeries,
             SUM((SELECT COUNT(*) FROM implant_item i WHERE i.surgery_id = s.surgery_id)) AS implants
      FROM surgery s
      WHERE s.status = 'COMPLETED'
      GROUP BY s.department_id, YEAR(s.start_time), MONTH(s.start_time)) m
JOIN department d ON d.department_id = m.department_id;
