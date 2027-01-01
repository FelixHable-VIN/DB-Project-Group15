USE implant_tracking_perf;

SELECT
    PARTITION_NAME,
    PARTITION_DESCRIPTION,
    TABLE_ROWS
FROM information_schema.PARTITIONS
WHERE TABLE_SCHEMA = 'implant_tracking_perf'
  AND TABLE_NAME = 'audit_log'
ORDER BY PARTITION_ORDINAL_POSITION;

-- Unrestricted query

EXPLAIN FORMAT=TRADITIONAL
SELECT audit_id, changed_at
FROM audit_log;

-- Date-restricted query

EXPLAIN FORMAT=TRADITIONAL
SELECT audit_id, changed_at
FROM audit_log
WHERE changed_at >= '2027-01-01'
  AND changed_at < '2028-01-01';