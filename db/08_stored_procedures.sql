USE implant_tracking;

DROP PROCEDURE IF EXISTS register_surgery;

DELIMITER $$

CREATE PROCEDURE register_surgery (
    IN p_patient_id INT UNSIGNED,
    IN p_or_id SMALLINT UNSIGNED,
    IN p_department_id SMALLINT UNSIGNED,
    IN p_procedure_name VARCHAR(150),
    IN p_procedure_code VARCHAR(10),
    IN p_urgency VARCHAR(20),
    IN p_status VARCHAR(20),
    IN p_start_time DATETIME,
    IN p_end_time DATETIME,
    IN p_notes TEXT,
    IN p_team JSON,
    IN p_items JSON,
    OUT p_surgery_id INT UNSIGNED
)
BEGIN
    DECLARE v_lead_count INT;
    DECLARE v_updated_items INT;

    -- Undo all changes if any operation fails
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        SET p_surgery_id = NULL;
        RESIGNAL;
    END;

    SET p_surgery_id = NULL;

    START TRANSACTION;

    -- Validate surgery status
    IF p_status IS NULL OR p_status NOT IN (
        'SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid surgery status';
    END IF;

    -- Validate urgency
    IF p_urgency IS NULL OR p_urgency NOT IN (
        'ELECTIVE', 'URGENT', 'EMERGENCY'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid surgery urgency';
    END IF;

    -- Validate JSON input
    IF p_team IS NULL OR JSON_TYPE(p_team) <> 'ARRAY' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Surgical team must be a JSON array';
    END IF;

    IF p_items IS NULL OR JSON_TYPE(p_items) <> 'ARRAY' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Implant items must be a JSON array';
    END IF;

    -- Every surgery must have exactly one lead surgeon
    SELECT COUNT(*) INTO v_lead_count
    FROM JSON_TABLE(
        p_team, '$[*]'
        COLUMNS (
            staff_id INT PATH '$.staff_id',
            team_role VARCHAR(30) PATH '$.team_role'
        )
    ) AS jt
    WHERE jt.team_role = 'LEAD_SURGEON';

    IF v_lead_count <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Exactly one lead surgeon is required';
    END IF;

    -- Validate staff members and assigned roles
    IF EXISTS (
        SELECT 1
        FROM JSON_TABLE(
            p_team, '$[*]'
            COLUMNS (
                staff_id INT PATH '$.staff_id',
                team_role VARCHAR(30) PATH '$.team_role'
            )
        ) AS jt
        LEFT JOIN staff st ON st.staff_id = jt.staff_id
        WHERE st.staff_id IS NULL
           OR st.is_active = FALSE
           OR jt.team_role IS NULL
           OR jt.team_role NOT IN (
               'LEAD_SURGEON',
               'ASSISTANT_SURGEON',
               'ANAESTHETIST',
               'SCRUB_NURSE',
               'CIRCULATING_NURSE'
           )
           OR (
               jt.team_role = 'LEAD_SURGEON'
               AND st.staff_type <> 'SURGEON'
           )
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid surgical team member';
    END IF;

    -- Check staff double booking
    IF p_status <> 'CANCELLED' AND EXISTS (
        SELECT 1
        FROM JSON_TABLE(
            p_team, '$[*]'
            COLUMNS (
                staff_id INT PATH '$.staff_id'
            )
        ) AS jt
        JOIN surgery_team st ON st.staff_id = jt.staff_id
        JOIN surgery s ON s.surgery_id = st.surgery_id
        WHERE s.status <> 'CANCELLED'
          AND s.start_time < p_end_time
          AND s.end_time > p_start_time
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Surgical team member is already booked';
    END IF;

    -- Step 1: Register the surgery
    INSERT INTO surgery (
        patient_id, or_id, department_id,
        procedure_name, procedure_code,
        urgency, status, start_time,
        end_time, notes
    )
    VALUES (
        p_patient_id, p_or_id, p_department_id,
        p_procedure_name, p_procedure_code,
        p_urgency, p_status, p_start_time,
        p_end_time, p_notes
    );

    SET p_surgery_id = LAST_INSERT_ID();

    -- Step 2: Register the surgical team
    INSERT INTO surgery_team (
        surgery_id, staff_id, team_role
    )
    SELECT p_surgery_id, jt.staff_id, jt.team_role
    FROM JSON_TABLE(
        p_team, '$[*]'
        COLUMNS (
            staff_id INT PATH '$.staff_id',
            team_role VARCHAR(30) PATH '$.team_role'
        )
    ) AS jt;

    -- Step 3: Assign implant items
    UPDATE implant_item i
    JOIN JSON_TABLE(
        p_items, '$[*]'
        COLUMNS (
            item_id INT PATH '$.item_id',
            implant_site VARCHAR(50) PATH '$.implant_site'
        )
    ) AS jt ON i.item_id = jt.item_id
    SET i.status = 'IMPLANTED',
        i.surgery_id = p_surgery_id,
        i.implant_site = jt.implant_site
    WHERE i.status = 'IN_STOCK';

    SET v_updated_items = ROW_COUNT();

    -- All requested items must be successfully assigned
    IF v_updated_items <> JSON_LENGTH(p_items) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'One or more implant items are unavailable';
    END IF;

    COMMIT;
END$$

DELIMITER ;

DROP PROCEDURE IF EXISTS update_surgery;

DELIMITER $$

CREATE PROCEDURE update_surgery (
    IN p_surgery_id INT UNSIGNED,
    IN p_patient_id INT UNSIGNED,
    IN p_or_id SMALLINT UNSIGNED,
    IN p_department_id SMALLINT UNSIGNED,
    IN p_procedure_name VARCHAR(150),
    IN p_procedure_code VARCHAR(10),
    IN p_urgency VARCHAR(20),
    IN p_status VARCHAR(20),
    IN p_start_time DATETIME,
    IN p_end_time DATETIME,
    IN p_notes TEXT,
    IN p_team JSON,
    IN p_items JSON
)
BEGIN
    DECLARE v_old_patient_id INT UNSIGNED DEFAULT NULL;
    DECLARE v_lead_count INT;
    DECLARE v_updated_items INT;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- Check that the surgery exists and lock its record
    SELECT patient_id INTO v_old_patient_id
    FROM surgery
    WHERE surgery_id = p_surgery_id
    FOR UPDATE;

    IF v_old_patient_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Surgery does not exist';
    END IF;

    -- Validate surgery status
    IF p_status IS NULL OR p_status NOT IN (
        'SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid surgery status';
    END IF;

    -- Validate urgency
    IF p_urgency IS NULL OR p_urgency NOT IN (
        'ELECTIVE', 'URGENT', 'EMERGENCY'
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid surgery urgency';
    END IF;

    -- Validate JSON inputs
    IF p_team IS NULL OR JSON_TYPE(p_team) <> 'ARRAY' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Surgical team must be a JSON array';
    END IF;

    IF p_items IS NULL OR JSON_TYPE(p_items) <> 'ARRAY' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Implant items must be a JSON array';
    END IF;

    -- Protect existing patient records
    IF NOT (p_patient_id <=> v_old_patient_id) AND (
        EXISTS (
            SELECT 1 FROM implant_item
            WHERE surgery_id = p_surgery_id
        )
        OR EXISTS (
            SELECT 1 FROM follow_up
            WHERE surgery_id = p_surgery_id
        )
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Cannot change patient with existing medical records';
    END IF;

    -- Protect existing implantation history
    IF EXISTS (
        SELECT 1 FROM implant_item
        WHERE surgery_id = p_surgery_id
    ) AND p_status NOT IN ('COMPLETED', 'IN_PROGRESS') THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid status for surgery with existing implants';
    END IF;

    -- Validate existing implants against the new surgery date
    IF EXISTS (
        SELECT 1
        FROM implant_item i
        JOIN lot l ON i.lot_id = l.lot_id
        WHERE i.surgery_id = p_surgery_id
          AND (
              l.expiry_date <= DATE(p_start_time)
              OR l.received_date > DATE(p_start_time)
              OR EXISTS (
                  SELECT 1
                  FROM recall_lot rl
                  JOIN recall r ON rl.recall_id = r.recall_id
                  WHERE rl.lot_id = l.lot_id
                    AND r.issued_date <= DATE(p_start_time)
              )
          )
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'New surgery date invalidates existing implants';
    END IF;

    -- Protect follow-up dates
    IF EXISTS (
        SELECT 1
        FROM follow_up
        WHERE surgery_id = p_surgery_id
          AND visit_date < DATE(p_start_time)
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Surgery cannot occur after an existing follow-up';
    END IF;

    -- Require exactly one lead surgeon
    SELECT COUNT(*) INTO v_lead_count
    FROM JSON_TABLE(
        p_team, '$[*]'
        COLUMNS (
            staff_id INT PATH '$.staff_id',
            team_role VARCHAR(30) PATH '$.team_role'
        )
    ) AS jt
    WHERE jt.team_role = 'LEAD_SURGEON';

    IF v_lead_count <> 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Exactly one lead surgeon is required';
    END IF;

    -- Validate staff and assigned roles
    IF EXISTS (
        SELECT 1
        FROM JSON_TABLE(
            p_team, '$[*]'
            COLUMNS (
                staff_id INT PATH '$.staff_id',
                team_role VARCHAR(30) PATH '$.team_role'
            )
        ) AS jt
        LEFT JOIN staff st ON st.staff_id = jt.staff_id
        WHERE st.staff_id IS NULL
           OR st.is_active = FALSE
           OR jt.team_role IS NULL
           OR jt.team_role NOT IN (
               'LEAD_SURGEON',
               'ASSISTANT_SURGEON',
               'ANAESTHETIST',
               'SCRUB_NURSE',
               'CIRCULATING_NURSE'
           )
           OR (
               jt.team_role = 'LEAD_SURGEON'
               AND st.staff_type <> 'SURGEON'
           )
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Invalid surgical team member';
    END IF;

    -- Check staff double booking, excluding current surgery
    IF p_status <> 'CANCELLED' AND EXISTS (
        SELECT 1
        FROM JSON_TABLE(
            p_team, '$[*]'
            COLUMNS (
                staff_id INT PATH '$.staff_id'
            )
        ) AS jt
        JOIN surgery_team st ON st.staff_id = jt.staff_id
        JOIN surgery s ON s.surgery_id = st.surgery_id
        WHERE s.surgery_id <> p_surgery_id
          AND s.status <> 'CANCELLED'
          AND s.start_time < p_end_time
          AND s.end_time > p_start_time
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Surgical team member is already booked';
    END IF;

    -- Step 1: Update surgery
    UPDATE surgery
    SET patient_id = p_patient_id,
        or_id = p_or_id,
        department_id = p_department_id,
        procedure_name = p_procedure_name,
        procedure_code = p_procedure_code,
        urgency = p_urgency,
        status = p_status,
        start_time = p_start_time,
        end_time = p_end_time,
        notes = p_notes
    WHERE surgery_id = p_surgery_id;

    -- Step 2: Replace surgical team
    DELETE FROM surgery_team
    WHERE surgery_id = p_surgery_id;

    INSERT INTO surgery_team (
        surgery_id, staff_id, team_role
    )
    SELECT p_surgery_id, jt.staff_id, jt.team_role
    FROM JSON_TABLE(
        p_team, '$[*]'
        COLUMNS (
            staff_id INT PATH '$.staff_id',
            team_role VARCHAR(30) PATH '$.team_role'
        )
    ) AS jt;

    -- Step 3: Assign additional implant items
    UPDATE implant_item i
    JOIN JSON_TABLE(
        p_items, '$[*]'
        COLUMNS (
            item_id INT PATH '$.item_id',
            implant_site VARCHAR(50) PATH '$.implant_site'
        )
    ) AS jt ON i.item_id = jt.item_id
    SET i.status = 'IMPLANTED',
        i.surgery_id = p_surgery_id,
        i.implant_site = jt.implant_site
    WHERE i.status = 'IN_STOCK';

    SET v_updated_items = ROW_COUNT();

    IF v_updated_items <> JSON_LENGTH(p_items) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'One or more implant items are unavailable';
    END IF;

    COMMIT;
END$$

DELIMITER ;

DROP PROCEDURE IF EXISTS recall_impact;

DELIMITER $$

CREATE PROCEDURE recall_impact (
    IN p_recall_id INT UNSIGNED
)
BEGIN

    -- Validate recall ID
    IF NOT EXISTS (
        SELECT 1
        FROM recall
        WHERE recall_id = p_recall_id
    ) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Recall does not exist';
    END IF;

    -- Retrieve affected patients and implants
    SELECT
        recall_id,
        reference_no,
        recall_class,
        issued_date,
        recall_status,
        item_id,
        serial_number,
        item_status,
        lot_number,
        product_name,
        surgery_id,
        surgery_date,
        department_code,
        patient_id,
        mrn,
        patient_first_name,
        patient_last_name,
        patient_phone,
        lead_surgeon_id,
        lead_surgeon,
        last_follow_up,
        last_severity
    FROM v_recall_impact
    WHERE recall_id = p_recall_id
    ORDER BY
        patient_last_name,
        patient_first_name,
        surgery_date,
        item_id;

END$$

DELIMITER ;