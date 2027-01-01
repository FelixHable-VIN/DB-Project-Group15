USE implant_tracking;

DROP TRIGGER IF EXISTS trg_surgery_audit_ins;
DROP TRIGGER IF EXISTS trg_surgery_audit_upd;
DROP TRIGGER IF EXISTS trg_surgery_audit_del;

-- Audit surgery INSERT

CREATE TRIGGER trg_surgery_audit_ins
AFTER INSERT ON surgery
FOR EACH ROW
INSERT INTO audit_log (
    table_name, record_id, action, db_user,
    app_user_id, old_data, new_data
)
VALUES (
    'surgery', NEW.surgery_id, 'INSERT',
    CURRENT_USER(), @app_user_id, NULL,
    JSON_OBJECT(
        'surgery_id', NEW.surgery_id,
        'patient_id', NEW.patient_id,
        'or_id', NEW.or_id,
        'department_id', NEW.department_id,
        'procedure_name', NEW.procedure_name,
        'procedure_code', NEW.procedure_code,
        'urgency', NEW.urgency,
        'status', NEW.status,
        'start_time', NEW.start_time,
        'end_time', NEW.end_time,
        'notes', NEW.notes,
        'created_at', NEW.created_at
    )
);


-- Audit surgery UPDATE

CREATE TRIGGER trg_surgery_audit_upd
AFTER UPDATE ON surgery
FOR EACH ROW
INSERT INTO audit_log (
    table_name, record_id, action, db_user,
    app_user_id, old_data, new_data
)
VALUES (
    'surgery', NEW.surgery_id, 'UPDATE',
    CURRENT_USER(), @app_user_id,
    JSON_OBJECT(
        'surgery_id', OLD.surgery_id,
        'patient_id', OLD.patient_id,
        'or_id', OLD.or_id,
        'department_id', OLD.department_id,
        'procedure_name', OLD.procedure_name,
        'procedure_code', OLD.procedure_code,
        'urgency', OLD.urgency,
        'status', OLD.status,
        'start_time', OLD.start_time,
        'end_time', OLD.end_time,
        'notes', OLD.notes,
        'created_at', OLD.created_at
    ),
    JSON_OBJECT(
        'surgery_id', NEW.surgery_id,
        'patient_id', NEW.patient_id,
        'or_id', NEW.or_id,
        'department_id', NEW.department_id,
        'procedure_name', NEW.procedure_name,
        'procedure_code', NEW.procedure_code,
        'urgency', NEW.urgency,
        'status', NEW.status,
        'start_time', NEW.start_time,
        'end_time', NEW.end_time,
        'notes', NEW.notes,
        'created_at', NEW.created_at
    )
);


-- Audit surgery DELETE

CREATE TRIGGER trg_surgery_audit_del
AFTER DELETE ON surgery
FOR EACH ROW
INSERT INTO audit_log (
    table_name, record_id, action, db_user,
    app_user_id, old_data, new_data
)
VALUES (
    'surgery', OLD.surgery_id, 'DELETE',
    CURRENT_USER(), @app_user_id,
    JSON_OBJECT(
        'surgery_id', OLD.surgery_id,
        'patient_id', OLD.patient_id,
        'or_id', OLD.or_id,
        'department_id', OLD.department_id,
        'procedure_name', OLD.procedure_name,
        'procedure_code', OLD.procedure_code,
        'urgency', OLD.urgency,
        'status', OLD.status,
        'start_time', OLD.start_time,
        'end_time', OLD.end_time,
        'notes', OLD.notes,
        'created_at', OLD.created_at
    ),
    NULL
);

DROP TRIGGER IF EXISTS trg_item_audit_ins;
DROP TRIGGER IF EXISTS trg_item_audit_upd;
DROP TRIGGER IF EXISTS trg_item_audit_del;


-- Audit implant INSERT

CREATE TRIGGER trg_item_audit_ins
AFTER INSERT ON implant_item
FOR EACH ROW
INSERT INTO audit_log (
    table_name, record_id, action, db_user,
    app_user_id, old_data, new_data
)
VALUES (
    'implant_item', NEW.item_id, 'INSERT',
    CURRENT_USER(), @app_user_id, NULL,
    JSON_OBJECT(
        'item_id', NEW.item_id,
        'lot_id', NEW.lot_id,
        'serial_number', NEW.serial_number,
        'status', NEW.status,
        'surgery_id', NEW.surgery_id,
        'implant_site', NEW.implant_site
    )
);


-- Audit implant UPDATE

CREATE TRIGGER trg_item_audit_upd
AFTER UPDATE ON implant_item
FOR EACH ROW
INSERT INTO audit_log (
    table_name, record_id, action, db_user,
    app_user_id, old_data, new_data
)
VALUES (
    'implant_item', NEW.item_id, 'UPDATE',
    CURRENT_USER(), @app_user_id,
    JSON_OBJECT(
        'item_id', OLD.item_id,
        'lot_id', OLD.lot_id,
        'serial_number', OLD.serial_number,
        'status', OLD.status,
        'surgery_id', OLD.surgery_id,
        'implant_site', OLD.implant_site
    ),
    JSON_OBJECT(
        'item_id', NEW.item_id,
        'lot_id', NEW.lot_id,
        'serial_number', NEW.serial_number,
        'status', NEW.status,
        'surgery_id', NEW.surgery_id,
        'implant_site', NEW.implant_site
    )
);


-- Audit implant DELETE

CREATE TRIGGER trg_item_audit_del
AFTER DELETE ON implant_item
FOR EACH ROW
INSERT INTO audit_log (
    table_name, record_id, action, db_user,
    app_user_id, old_data, new_data
)
VALUES (
    'implant_item', OLD.item_id, 'DELETE',
    CURRENT_USER(), @app_user_id,
    JSON_OBJECT(
        'item_id', OLD.item_id,
        'lot_id', OLD.lot_id,
        'serial_number', OLD.serial_number,
        'status', OLD.status,
        'surgery_id', OLD.surgery_id,
        'implant_site', OLD.implant_site
    ),
    NULL
);