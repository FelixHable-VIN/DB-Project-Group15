USE implant_tracking;

-- 1. Consolidated surgery overview

CREATE OR REPLACE VIEW v_surgery_overview AS
SELECT
    s.surgery_id,
    s.patient_id,
    s.procedure_name,
    s.status,
    s.urgency,
    s.start_time,
    s.end_time,
    TIMESTAMPDIFF(
        MINUTE, s.start_time, s.end_time
    ) AS duration_minutes,
    d.code AS department_code,
    r.room_code,
    CONCAT(st.first_name, ' ', st.last_name)
        AS lead_surgeon,
    COALESCE(t.team_count, 0) AS team_count,
    COALESCE(i.implant_count, 0) AS implant_count,
    COALESCE(f.follow_up_count, 0) AS follow_up_count,
    f.last_follow_up
FROM surgery s
JOIN department d
    ON s.department_id = d.department_id
JOIN operating_room r
    ON s.or_id = r.or_id
LEFT JOIN surgery_team lt
    ON s.surgery_id = lt.surgery_id
    AND lt.team_role = 'LEAD_SURGEON'
LEFT JOIN staff st
    ON lt.staff_id = st.staff_id
LEFT JOIN (
    SELECT surgery_id, COUNT(*) AS team_count
    FROM surgery_team
    GROUP BY surgery_id
) t ON s.surgery_id = t.surgery_id
LEFT JOIN (
    SELECT surgery_id, COUNT(*) AS implant_count
    FROM implant_item
    WHERE surgery_id IS NOT NULL
    GROUP BY surgery_id
) i ON s.surgery_id = i.surgery_id
LEFT JOIN (
    SELECT
        surgery_id,
        COUNT(*) AS follow_up_count,
        MAX(visit_date) AS last_follow_up
    FROM follow_up
    GROUP BY surgery_id
) f ON s.surgery_id = f.surgery_id;

-- 2. Recall management summary

CREATE OR REPLACE VIEW v_recall_summary AS
SELECT
    r.recall_id,
    r.reference_no,
    r.title,
    r.recall_class,
    r.issued_date,
    r.closed_date,

    CASE
        WHEN r.closed_date IS NULL THEN 'OPEN'
        ELSE 'CLOSED'
    END AS recall_status,

    COUNT(DISTINCT v.patient_id) AS affected_patients,

    COUNT(DISTINCT v.item_id) AS affected_items,

    COUNT(DISTINCT v.surgery_id) AS affected_surgeries,

    COUNT(DISTINCT CASE
        WHEN v.last_follow_up >= r.issued_date
        THEN v.surgery_id
    END) AS surgeries_with_post_recall_follow_up,

    COUNT(DISTINCT CASE
        WHEN v.last_follow_up IS NULL
          OR v.last_follow_up < r.issued_date
        THEN v.surgery_id
    END) AS surgeries_without_post_recall_follow_up

FROM recall r
LEFT JOIN v_recall_impact v
    ON r.recall_id = v.recall_id
GROUP BY
    r.recall_id,
    r.reference_no,
    r.title,
    r.recall_class,
    r.issued_date,
    r.closed_date;

-- 3. Vendor-level complication statistics

CREATE OR REPLACE VIEW v_vendor_complication_summary AS
SELECT
    vendor_id,
    vendor_name,

    COUNT(DISTINCT product_id) AS product_count,

    SUM(items_implanted) AS total_implants,

    SUM(items_with_complication)
        AS total_complications,

    ROUND(
        100.0 * SUM(items_with_complication)
        / NULLIF(SUM(items_implanted), 0),
        2
    ) AS complication_rate_pct

FROM v_complication_rate_product
GROUP BY
    vendor_id,
    vendor_name;