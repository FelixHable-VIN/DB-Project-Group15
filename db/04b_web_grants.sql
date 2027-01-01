-- 04b_web_grants.sql : extra privileges the web interface (web/) needs.
-- Run as root after 04_security.sql. Adds to the roles defined there.
USE implant_tracking;

-- surgeon: record implants, and replace team members and follow-up items.
-- Only the three columns that change when an item is implanted or explanted.
-- Can be revoked once register_surgery and update_surgery exist.
GRANT UPDATE (status, surgery_id, implant_site) ON implant_tracking.implant_item TO 'surgeon';
GRANT DELETE ON implant_tracking.surgery_team   TO 'surgeon';
GRANT DELETE ON implant_tracking.follow_up_item TO 'surgeon';

-- stock_clerk: see which lots are recalled (these tables hold no patient data)
GRANT SELECT ON implant_tracking.recall     TO 'stock_clerk';
GRANT SELECT ON implant_tracking.recall_lot TO 'stock_clerk';

-- quality_officer: recalled items, and statistics without names or notes
GRANT SELECT ON implant_tracking.implant_item TO 'quality_officer';
GRANT SELECT ON implant_tracking.department   TO 'quality_officer';
GRANT SELECT ON implant_tracking.operating_room TO 'quality_officer';
GRANT SELECT (surgery_id, department_id, status, start_time)
  ON implant_tracking.surgery TO 'quality_officer';
GRANT SELECT (surgery_id, complication_type_id)
  ON implant_tracking.follow_up TO 'quality_officer';
-- Saving a recall replaces its list of lots
GRANT DELETE ON implant_tracking.recall_lot TO 'quality_officer';
GRANT SELECT (user_id, username) ON implant_tracking.app_user TO 'quality_officer';
