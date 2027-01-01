-- 12_web_procedure_grants.sql : lets the web interface call the stored procedures.
-- Run as root after 04b_web_grants.sql and 08_stored_procedures.sql.
-- The admin role already has all privileges on the database.
USE implant_tracking;

GRANT EXECUTE ON PROCEDURE implant_tracking.register_surgery TO 'surgeon';
GRANT EXECUTE ON PROCEDURE implant_tracking.update_surgery   TO 'surgeon';
GRANT EXECUTE ON PROCEDURE implant_tracking.recall_impact    TO 'surgeon', 'quality_officer';
