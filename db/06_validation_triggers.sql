USE implant_tracking;

DELIMITER //

-- Rule 1: Prevent a future date of birth

DROP TRIGGER IF EXISTS trg_patient_dob_ins//

CREATE TRIGGER trg_patient_dob_ins
BEFORE INSERT ON patient
FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Patient date of birth cannot be in the future';
    END IF;
END//

DROP TRIGGER IF EXISTS trg_patient_dob_upd//

CREATE TRIGGER trg_patient_dob_upd
BEFORE UPDATE ON patient
FOR EACH ROW
BEGIN
    IF NEW.date_of_birth > CURDATE() THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Patient date of birth cannot be in the future';
    END IF;
END//

-- Rule 2: Prevent staff from supervising themselves

DROP TRIGGER IF EXISTS trg_staff_supervisor_ins//

CREATE TRIGGER trg_staff_supervisor_ins
BEFORE INSERT ON staff
FOR EACH ROW
BEGIN
    IF NEW.staff_id = NEW.supervisor_id THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'A staff member cannot supervise themselves';
    END IF;
END//

DROP TRIGGER IF EXISTS trg_staff_supervisor_upd//

CREATE TRIGGER trg_staff_supervisor_upd
BEFORE UPDATE ON staff
FOR EACH ROW
BEGIN
    IF NEW.staff_id = NEW.supervisor_id THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'A staff member cannot supervise themselves';
    END IF;
END//

DELIMITER ;


DELIMITER //

-- Rule 3: Prevent follow-ups before the surgery date

DROP TRIGGER IF EXISTS trg_follow_up_date_ins//

CREATE TRIGGER trg_follow_up_date_ins
BEFORE INSERT ON follow_up
FOR EACH ROW
BEGIN
    IF EXISTS (
        SELECT 1
        FROM surgery
        WHERE surgery_id = NEW.surgery_id
        AND NEW.visit_date < DATE(start_time)
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Follow-up date cannot precede surgery';
    END IF;
END//

DROP TRIGGER IF EXISTS trg_follow_up_date_upd//

CREATE TRIGGER trg_follow_up_date_upd
BEFORE UPDATE ON follow_up
FOR EACH ROW
BEGIN
    IF EXISTS (
        SELECT 1
        FROM surgery
        WHERE surgery_id = NEW.surgery_id
        AND NEW.visit_date < DATE(start_time)
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Follow-up date cannot precede surgery';
    END IF;
END//

-- Rule 4: Recalled lot must belong to the recalling vendor

DROP TRIGGER IF EXISTS trg_recall_vendor_ins//

CREATE TRIGGER trg_recall_vendor_ins
BEFORE INSERT ON recall_lot
FOR EACH ROW
BEGIN
    IF EXISTS (
        SELECT 1
        FROM recall r
        JOIN lot l ON l.lot_id = NEW.lot_id
        JOIN product p ON l.product_id = p.product_id
        WHERE r.recall_id = NEW.recall_id
        AND r.vendor_id <> p.vendor_id
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Recalled lot belongs to a different vendor';
    END IF;
END//

DROP TRIGGER IF EXISTS trg_recall_vendor_upd//

CREATE TRIGGER trg_recall_vendor_upd
BEFORE UPDATE ON recall_lot
FOR EACH ROW
BEGIN
    IF EXISTS (
        SELECT 1
        FROM recall r
        JOIN lot l ON l.lot_id = NEW.lot_id
        JOIN product p ON l.product_id = p.product_id
        WHERE r.recall_id = NEW.recall_id
        AND r.vendor_id <> p.vendor_id
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Recalled lot belongs to a different vendor';
    END IF;
END//

DELIMITER ;

-- Implant validation triggers

DROP TRIGGER IF EXISTS trg_implant_validate_ins;
DROP TRIGGER IF EXISTS trg_implant_validate_upd;

DELIMITER $$

CREATE TRIGGER trg_implant_validate_ins
BEFORE INSERT ON implant_item
FOR EACH ROW
BEGIN
    DECLARE v_surgery_date DATE;
    DECLARE v_surgery_status VARCHAR(20);
    DECLARE v_expiry_date DATE;
    DECLARE v_received_date DATE;

    IF NEW.status IN ('IMPLANTED', 'EXPLANTED') THEN

        SELECT DATE(start_time), status
        INTO v_surgery_date, v_surgery_status
        FROM surgery
        WHERE surgery_id = NEW.surgery_id;

        SELECT expiry_date, received_date
        INTO v_expiry_date, v_received_date
        FROM lot
        WHERE lot_id = NEW.lot_id;

        IF v_surgery_status NOT IN ('COMPLETED', 'IN_PROGRESS') THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid surgery status for implantation';
        END IF;

        IF v_expiry_date <= v_surgery_date THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot implant an expired item';
        END IF;

        IF v_received_date > v_surgery_date THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot implant an item before receipt';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM recall_lot rl
            JOIN recall r ON rl.recall_id = r.recall_id
            WHERE rl.lot_id = NEW.lot_id
              AND r.issued_date <= v_surgery_date
        ) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot implant a recalled item';
        END IF;

    END IF;
END$$


CREATE TRIGGER trg_implant_validate_upd
BEFORE UPDATE ON implant_item
FOR EACH ROW
BEGIN
    DECLARE v_surgery_date DATE;
    DECLARE v_surgery_status VARCHAR(20);
    DECLARE v_expiry_date DATE;
    DECLARE v_received_date DATE;

    -- Preserve existing implantation history
    IF OLD.status IN ('IMPLANTED', 'EXPLANTED') THEN

        IF NOT (NEW.surgery_id <=> OLD.surgery_id) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot change the surgery of an implanted item';
        END IF;

        IF NEW.lot_id <> OLD.lot_id THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot change the lot of an implanted item';
        END IF;

        IF NEW.status NOT IN ('IMPLANTED', 'EXPLANTED')
           OR (OLD.status = 'EXPLANTED' AND NEW.status <> 'EXPLANTED') THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid implant status transition';
        END IF;

    ELSEIF NEW.status IN ('IMPLANTED', 'EXPLANTED') THEN

        SELECT DATE(start_time), status
        INTO v_surgery_date, v_surgery_status
        FROM surgery
        WHERE surgery_id = NEW.surgery_id;

        SELECT expiry_date, received_date
        INTO v_expiry_date, v_received_date
        FROM lot
        WHERE lot_id = NEW.lot_id;

        IF v_surgery_status NOT IN ('COMPLETED', 'IN_PROGRESS') THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid surgery status for implantation';
        END IF;

        IF v_expiry_date <= v_surgery_date THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot implant an expired item';
        END IF;

        IF v_received_date > v_surgery_date THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot implant an item before receipt';
        END IF;

        IF EXISTS (
            SELECT 1
            FROM recall_lot rl
            JOIN recall r ON rl.recall_id = r.recall_id
            WHERE rl.lot_id = NEW.lot_id
              AND r.issued_date <= v_surgery_date
        ) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Cannot implant a recalled item';
        END IF;

    END IF;
END$$

DELIMITER ;

-- Operating room double-booking prevention

DROP TRIGGER IF EXISTS trg_surgery_overlap_ins;
DROP TRIGGER IF EXISTS trg_surgery_overlap_upd;

DELIMITER $$

CREATE TRIGGER trg_surgery_overlap_ins
BEFORE INSERT ON surgery
FOR EACH ROW
BEGIN
    IF NEW.status <> 'CANCELLED' THEN
        IF EXISTS (
            SELECT 1
            FROM surgery s
            WHERE s.or_id = NEW.or_id
              AND s.status <> 'CANCELLED'
              AND s.start_time < NEW.end_time
              AND s.end_time > NEW.start_time
        ) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Operating room is already booked during this period';
        END IF;
    END IF;
END$$


CREATE TRIGGER trg_surgery_overlap_upd
BEFORE UPDATE ON surgery
FOR EACH ROW
BEGIN
    IF NEW.status <> 'CANCELLED' THEN
        IF EXISTS (
            SELECT 1
            FROM surgery s
            WHERE s.or_id = NEW.or_id
              AND s.surgery_id <> OLD.surgery_id
              AND s.status <> 'CANCELLED'
              AND s.start_time < NEW.end_time
              AND s.end_time > NEW.start_time
        ) THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Operating room is already booked during this period';
        END IF;
    END IF;
END$$

DELIMITER ;