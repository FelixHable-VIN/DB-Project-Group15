USE implant_tracking;

-- Department surgery statistics
CREATE INDEX ix_surgery_dept_status_time
ON surgery (
    department_id,
    status,
    start_time
);

-- Complication reporting
CREATE INDEX ix_fu_severity_visit
ON follow_up (
    severity,
    visit_date
);

-- Latest follow-up retrieval
CREATE INDEX ix_fu_surgery_latest
ON follow_up (
    surgery_id,
    visit_date DESC,
    follow_up_id DESC
);

-- Recent audit history
CREATE INDEX ix_audit_recent
ON audit_log (
    table_name,
    action,
    changed_at DESC,
    audit_id DESC,
    record_id
);

ANALYZE TABLE surgery, follow_up, audit_log;