-- 04_security.sql : roles and accounts. Run as root after 01, 02 and 03.
-- Replace every ChangeMe password. Do not commit real passwords.
USE implant_tracking;

CREATE ROLE IF NOT EXISTS 'admin', 'surgeon', 'stock_clerk', 'quality_officer';

-- admin
GRANT ALL PRIVILEGES ON implant_tracking.* TO 'admin';

-- surgeon: read clinical data, write surgeries and follow-ups
GRANT SELECT ON implant_tracking.department        TO 'surgeon';
GRANT SELECT ON implant_tracking.staff             TO 'surgeon';
GRANT SELECT ON implant_tracking.operating_room    TO 'surgeon';
GRANT SELECT ON implant_tracking.patient           TO 'surgeon';
GRANT SELECT ON implant_tracking.vendor            TO 'surgeon';
GRANT SELECT ON implant_tracking.product           TO 'surgeon';
GRANT SELECT ON implant_tracking.lot               TO 'surgeon';
GRANT SELECT ON implant_tracking.implant_item      TO 'surgeon';
GRANT SELECT ON implant_tracking.complication_type TO 'surgeon';
GRANT SELECT ON implant_tracking.recall            TO 'surgeon';
GRANT SELECT ON implant_tracking.recall_lot        TO 'surgeon';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.surgery        TO 'surgeon';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.surgery_team   TO 'surgeon';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.follow_up      TO 'surgeon';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.follow_up_item TO 'surgeon';
GRANT SELECT ON implant_tracking.v_implant_item_state      TO 'surgeon';
GRANT SELECT ON implant_tracking.v_recall_impact           TO 'surgeon';
GRANT SELECT ON implant_tracking.v_stock_expiring_90d      TO 'surgeon';
GRANT SELECT ON implant_tracking.v_complication_rate_product TO 'surgeon';
GRANT SELECT ON implant_tracking.v_or_utilization_daily    TO 'surgeon';
GRANT SELECT ON implant_tracking.v_department_monthly_stats TO 'surgeon';
-- Add once the procedures exist:
-- GRANT EXECUTE ON PROCEDURE implant_tracking.register_surgery TO 'surgeon';
-- GRANT EXECUTE ON PROCEDURE implant_tracking.update_surgery   TO 'surgeon';

-- stock_clerk: stock only, no patient data
GRANT SELECT, INSERT, UPDATE ON implant_tracking.vendor       TO 'stock_clerk';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.product      TO 'stock_clerk';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.lot          TO 'stock_clerk';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.implant_item TO 'stock_clerk';
GRANT SELECT ON implant_tracking.v_implant_item_state  TO 'stock_clerk';
GRANT SELECT ON implant_tracking.v_stock_expiring_90d  TO 'stock_clerk';

-- quality_officer: recalls, reports, audit
GRANT SELECT, INSERT, UPDATE ON implant_tracking.recall     TO 'quality_officer';
GRANT SELECT, INSERT, UPDATE ON implant_tracking.recall_lot TO 'quality_officer';
GRANT SELECT ON implant_tracking.vendor    TO 'quality_officer';  -- needed to pick lots
GRANT SELECT ON implant_tracking.product   TO 'quality_officer';
GRANT SELECT ON implant_tracking.lot       TO 'quality_officer';
GRANT SELECT ON implant_tracking.audit_log TO 'quality_officer';
GRANT SELECT ON implant_tracking.v_implant_item_state       TO 'quality_officer';
GRANT SELECT ON implant_tracking.v_recall_impact            TO 'quality_officer';
GRANT SELECT ON implant_tracking.v_stock_expiring_90d       TO 'quality_officer';
GRANT SELECT ON implant_tracking.v_complication_rate_product TO 'quality_officer';
GRANT SELECT ON implant_tracking.v_or_utilization_daily     TO 'quality_officer';
GRANT SELECT ON implant_tracking.v_department_monthly_stats TO 'quality_officer';

-- Accounts the Flask app connects with: one per role
CREATE USER IF NOT EXISTS 'app_admin'@'localhost'   IDENTIFIED BY 'ChangeMe_Admin1!'   DEFAULT ROLE 'admin';
CREATE USER IF NOT EXISTS 'app_surgeon'@'localhost' IDENTIFIED BY 'ChangeMe_Surgeon1!' DEFAULT ROLE 'surgeon';
CREATE USER IF NOT EXISTS 'app_stock'@'localhost'   IDENTIFIED BY 'ChangeMe_Stock1!'   DEFAULT ROLE 'stock_clerk';
CREATE USER IF NOT EXISTS 'app_quality'@'localhost' IDENTIFIED BY 'ChangeMe_Quality1!' DEFAULT ROLE 'quality_officer';

-- Used only by the login page, before the user's role is known
CREATE USER IF NOT EXISTS 'app_auth'@'localhost' IDENTIFIED BY 'ChangeMe_Auth1!';
GRANT SELECT, UPDATE (last_login) ON implant_tracking.app_user TO 'app_auth'@'localhost';
