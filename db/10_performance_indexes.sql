USE implant_tracking_perf;

-- Q1: Department, status and surgery date filtering
CREATE INDEX ix_surgery_dept_status_time
ON surgery (
    department_id,
    status,
    start_time
);


-- Q2: Complication severity and date filtering
CREATE INDEX ix_fu_severity_visit
ON follow_up (
    severity,
    visit_date
);


-- Q3: Latest follow-up retrieval
CREATE INDEX ix_fu_surgery_latest
ON follow_up (
    surgery_id,
    visit_date DESC,
    follow_up_id DESC
);


-- Q4: Recent audit history retrieval
CREATE INDEX ix_audit_recent
ON audit_log (
    table_name,
    action,
    changed_at DESC,
    audit_id DESC,
    record_id
);


-- Refresh optimizer statistics
ANALYZE TABLE surgery, follow_up, audit_log;