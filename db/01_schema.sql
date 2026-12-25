-- =====================================================================
-- Surgical Implant Traceability & OR Management System
-- COMP3030 · Group 15 · MySQL 8.0
-- 01_schema.sql : database, tables, keys, constraints (3NF)
-- Author: Felix Hable (Database Architect & Domain Lead)
--
-- Run:  mysql -u root -p < 01_schema.sql
-- Rebuilds the schema from scratch (drops the database first).
--
-- Out of scope of this file (other roles, schema is prepared for them):
--   stored procedures, further triggers, MySQL users/roles, extra tuning.
--   Views: 03_views.sql.
-- =====================================================================

DROP DATABASE IF EXISTS implant_tracking;
CREATE DATABASE implant_tracking
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE implant_tracking;

-- ---------------------------------------------------------------------
-- 1. Organisation: departments, staff, operating rooms
-- ---------------------------------------------------------------------
CREATE TABLE department (
  department_id   SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code            VARCHAR(10)  NOT NULL,          -- e.g. ORTH, CARD
  name            VARCHAR(100) NOT NULL,
  building        VARCHAR(50)  NULL,
  phone_ext       VARCHAR(10)  NULL,
  CONSTRAINT pk_department PRIMARY KEY (department_id),
  CONSTRAINT uq_department_code UNIQUE (code),
  CONSTRAINT uq_department_name UNIQUE (name),
  CONSTRAINT ck_department_code CHECK (code REGEXP '^[A-Z]{2,10}$')
) ENGINE=InnoDB;

CREATE TABLE staff (
  staff_id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  department_id   SMALLINT UNSIGNED NOT NULL,
  supervisor_id   INT UNSIGNED NULL,               -- recursive 1:N
  first_name      VARCHAR(50)  NOT NULL,
  last_name       VARCHAR(50)  NOT NULL,
  staff_type      ENUM('SURGEON','ASSISTANT','ANAESTHETIST','NURSE') NOT NULL,
  license_no      VARCHAR(20)  NOT NULL,           -- practising licence number
  email           VARCHAR(100) NOT NULL,
  phone           VARCHAR(20)  NULL,
  hire_date       DATE         NOT NULL,
  is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
  CONSTRAINT pk_staff PRIMARY KEY (staff_id),
  CONSTRAINT uq_staff_license UNIQUE (license_no),
  CONSTRAINT uq_staff_email UNIQUE (email),
  CONSTRAINT fk_staff_department FOREIGN KEY (department_id)
    REFERENCES department (department_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_staff_supervisor FOREIGN KEY (supervisor_id)
    REFERENCES staff (staff_id) ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT ck_staff_email CHECK (email LIKE '%_@_%._%')
  -- supervisor_id <> staff_id is to be enforced by a planned trigger (MySQL forbids CHECK
  -- on a column used in an FK with ON DELETE SET NULL).
) ENGINE=InnoDB;

CREATE TABLE operating_room (
  or_id           SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
  room_code       VARCHAR(10)  NOT NULL,           -- e.g. OR-01
  department_id   SMALLINT UNSIGNED NULL,          -- owning dept, NULL = shared
  floor_no        TINYINT      NOT NULL,
  is_hybrid       BOOLEAN      NOT NULL DEFAULT FALSE, -- imaging-equipped OR
  is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
  CONSTRAINT pk_operating_room PRIMARY KEY (or_id),
  CONSTRAINT uq_or_code UNIQUE (room_code),
  CONSTRAINT fk_or_department FOREIGN KEY (department_id)
    REFERENCES department (department_id) ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT ck_or_floor CHECK (floor_no BETWEEN -3 AND 30)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 2. Patients (sensitive data encrypted)
-- ---------------------------------------------------------------------
-- national_id_enc  = AES_ENCRYPT(national_id, key, iv)   (aes-256-cbc)
-- national_id_iv   = RANDOM_BYTES(16), one per row
-- national_id_hash = SHA2(CONCAT(pepper, national_id), 256) -> uniqueness and
--                    exact-match search without decrypting every row.
-- The key and pepper are NOT stored in the database; the Flask app passes them
-- per session (SET block_encryption_mode = 'aes-256-cbc'; @aes_key).
CREATE TABLE patient (
  patient_id        INT UNSIGNED NOT NULL AUTO_INCREMENT,
  mrn               CHAR(10)     NOT NULL,         -- medical record number
  national_id_enc   VARBINARY(64) NOT NULL,
  national_id_iv    BINARY(16)   NOT NULL,
  national_id_hash  BINARY(32)   NOT NULL,
  first_name        VARCHAR(50)  NOT NULL,
  last_name         VARCHAR(50)  NOT NULL,
  date_of_birth     DATE         NOT NULL,
  sex               ENUM('F','M','X') NOT NULL,
  phone             VARCHAR(20)  NULL,
  address           VARCHAR(200) NULL,
  created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT pk_patient PRIMARY KEY (patient_id),
  CONSTRAINT uq_patient_mrn UNIQUE (mrn),
  CONSTRAINT uq_patient_national_id UNIQUE (national_id_hash),
  CONSTRAINT ck_patient_mrn CHECK (mrn REGEXP '^MRN[0-9]{7}$'),
  CONSTRAINT ck_patient_dob CHECK (date_of_birth >= '1900-01-01')
  -- date_of_birth <= CURDATE() needs a trigger (CHECK must be deterministic).
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 3. Supply chain: vendors, products, lots, single implant items
-- ---------------------------------------------------------------------
CREATE TABLE vendor (
  vendor_id       SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
  name            VARCHAR(100) NOT NULL,
  country         CHAR(2)      NOT NULL,           -- ISO 3166-1 alpha-2
  contact_email   VARCHAR(100) NULL,
  phone           VARCHAR(20)  NULL,
  CONSTRAINT pk_vendor PRIMARY KEY (vendor_id),
  CONSTRAINT uq_vendor_name UNIQUE (name),
  CONSTRAINT ck_vendor_country CHECK (country REGEXP '^[A-Z]{2}$')
) ENGINE=InnoDB;

CREATE TABLE product (
  product_id      INT UNSIGNED NOT NULL AUTO_INCREMENT,
  vendor_id       SMALLINT UNSIGNED NOT NULL,
  catalog_no      VARCHAR(30)  NOT NULL,           -- vendor's reference number
  gtin            CHAR(14)     NULL,               -- UDI device identifier (GS1)
  name            VARCHAR(150) NOT NULL,
  category        ENUM('HIP','KNEE','SPINE','TRAUMA','CARDIAC','VASCULAR','OTHER') NOT NULL,
  risk_class      ENUM('I','IIa','IIb','III') NOT NULL,  -- EU MDR class
  CONSTRAINT pk_product PRIMARY KEY (product_id),
  CONSTRAINT uq_product_catalog UNIQUE (vendor_id, catalog_no),
  CONSTRAINT uq_product_gtin UNIQUE (gtin),
  CONSTRAINT fk_product_vendor FOREIGN KEY (vendor_id)
    REFERENCES vendor (vendor_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_product_gtin CHECK (gtin IS NULL OR gtin REGEXP '^[0-9]{14}$')
) ENGINE=InnoDB;

CREATE TABLE lot (
  lot_id            INT UNSIGNED NOT NULL AUTO_INCREMENT,
  product_id        INT UNSIGNED NOT NULL,
  lot_number        VARCHAR(30)  NOT NULL,
  manufacture_date  DATE         NOT NULL,
  expiry_date       DATE         NOT NULL,
  received_date     DATE         NOT NULL,         -- goods receipt at hospital
  CONSTRAINT pk_lot PRIMARY KEY (lot_id),
  CONSTRAINT uq_lot_number UNIQUE (product_id, lot_number),
  CONSTRAINT fk_lot_product FOREIGN KEY (product_id)
    REFERENCES product (product_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_lot_expiry   CHECK (expiry_date > manufacture_date),
  CONSTRAINT ck_lot_received CHECK (received_date >= manufacture_date)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 4. Surgeries and surgical team
-- ---------------------------------------------------------------------
CREATE TABLE surgery (
  surgery_id      INT UNSIGNED NOT NULL AUTO_INCREMENT,
  patient_id      INT UNSIGNED NOT NULL,
  or_id           SMALLINT UNSIGNED NOT NULL,
  department_id   SMALLINT UNSIGNED NOT NULL,      -- responsible department
  procedure_name  VARCHAR(150) NOT NULL,
  procedure_code  VARCHAR(10)  NULL,               -- e.g. ICD-10-PCS
  urgency         ENUM('ELECTIVE','URGENT','EMERGENCY') NOT NULL DEFAULT 'ELECTIVE',
  status          ENUM('SCHEDULED','IN_PROGRESS','COMPLETED','CANCELLED') NOT NULL DEFAULT 'SCHEDULED',
  start_time      DATETIME     NOT NULL,           -- OR booked from
  end_time        DATETIME     NOT NULL,           -- OR booked until
  notes           TEXT         NULL,
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT pk_surgery PRIMARY KEY (surgery_id),
  CONSTRAINT fk_surgery_patient FOREIGN KEY (patient_id)
    REFERENCES patient (patient_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_surgery_or FOREIGN KEY (or_id)
    REFERENCES operating_room (or_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_surgery_department FOREIGN KEY (department_id)
    REFERENCES department (department_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_surgery_time CHECK (end_time > start_time),
  CONSTRAINT ck_surgery_duration CHECK (end_time <= start_time + INTERVAL 24 HOUR)
  -- OR double booking (overlapping intervals) is to be blocked by a planned trigger.
) ENGINE=InnoDB;

CREATE TABLE surgery_team (
  surgery_id      INT UNSIGNED NOT NULL,
  staff_id        INT UNSIGNED NOT NULL,
  team_role       ENUM('LEAD_SURGEON','ASSISTANT_SURGEON','ANAESTHETIST',
                       'SCRUB_NURSE','CIRCULATING_NURSE') NOT NULL,
  CONSTRAINT pk_surgery_team PRIMARY KEY (surgery_id, staff_id),
  -- functional unique index: the expression equals surgery_id only for the
  -- lead surgeon, so at most one lead surgeon per surgery (NULLs are not
  -- compared). No extra column in the logical table (MySQL >= 8.0.13).
  CONSTRAINT uq_one_lead_surgeon UNIQUE ((IF(team_role = 'LEAD_SURGEON', surgery_id, NULL))),
  CONSTRAINT fk_team_surgery FOREIGN KEY (surgery_id)
    REFERENCES surgery (surgery_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_team_staff FOREIGN KEY (staff_id)
    REFERENCES staff (staff_id) ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 5. Implant items (one row per physical device / serial number)
-- ---------------------------------------------------------------------
-- surgery_id IS NULL while in stock; set when implanted.
-- Expiry and recall state are NOT stored here (derived from lot / recall_lot)
-- to stay in 3NF; planned triggers will check them at implantation time.
CREATE TABLE implant_item (
  item_id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  lot_id          INT UNSIGNED NOT NULL,
  serial_number   VARCHAR(30)  NOT NULL,
  status          ENUM('IN_STOCK','IMPLANTED','QUARANTINED','EXPLANTED','DISCARDED')
                  NOT NULL DEFAULT 'IN_STOCK',
  surgery_id      INT UNSIGNED NULL,
  implant_site    VARCHAR(50)  NULL,               -- e.g. 'left hip'
  CONSTRAINT pk_implant_item PRIMARY KEY (item_id),
  CONSTRAINT uq_item_serial UNIQUE (lot_id, serial_number),
  CONSTRAINT fk_item_lot FOREIGN KEY (lot_id)
    REFERENCES lot (lot_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_item_surgery FOREIGN KEY (surgery_id)
    REFERENCES surgery (surgery_id) ON UPDATE RESTRICT ON DELETE RESTRICT,
  -- implanted (or later explanted) items must reference their surgery,
  -- items in stock / quarantine / discarded must not.
  CONSTRAINT ck_item_status_surgery CHECK (
       (status IN ('IMPLANTED','EXPLANTED') AND surgery_id IS NOT NULL)
    OR (status IN ('IN_STOCK','QUARANTINED','DISCARDED') AND surgery_id IS NULL)),
  CONSTRAINT ck_item_site CHECK (surgery_id IS NOT NULL OR implant_site IS NULL)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 6. Follow-up and complications
-- ---------------------------------------------------------------------
CREATE TABLE complication_type (
  complication_type_id SMALLINT UNSIGNED NOT NULL AUTO_INCREMENT,
  code            VARCHAR(10)  NOT NULL,
  name            VARCHAR(100) NOT NULL,
  is_device_related BOOLEAN    NOT NULL,           -- counts for product statistics
  CONSTRAINT pk_complication_type PRIMARY KEY (complication_type_id),
  CONSTRAINT uq_complication_code UNIQUE (code),
  CONSTRAINT uq_complication_name UNIQUE (name)
) ENGINE=InnoDB;

CREATE TABLE follow_up (
  follow_up_id    INT UNSIGNED NOT NULL AUTO_INCREMENT,
  surgery_id      INT UNSIGNED NOT NULL,
  recorded_by     INT UNSIGNED NOT NULL,           -- staff member
  visit_date      DATE         NOT NULL,
  complication_type_id SMALLINT UNSIGNED NULL,     -- NULL = no complication
  severity        ENUM('NONE','MILD','MODERATE','SEVERE','LIFE_THREATENING')
                  NOT NULL DEFAULT 'NONE',
  revision_required BOOLEAN    NOT NULL DEFAULT FALSE,
  notes           TEXT         NULL,
  CONSTRAINT pk_follow_up PRIMARY KEY (follow_up_id),
  CONSTRAINT fk_fu_surgery FOREIGN KEY (surgery_id)
    REFERENCES surgery (surgery_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_fu_staff FOREIGN KEY (recorded_by)
    REFERENCES staff (staff_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_fu_complication FOREIGN KEY (complication_type_id)
    REFERENCES complication_type (complication_type_id) ON UPDATE RESTRICT ON DELETE RESTRICT,
    -- RESTRICT (not CASCADE): MySQL forbids CHECK on columns with FK actions
  CONSTRAINT ck_fu_severity CHECK (
       (complication_type_id IS NULL     AND severity =  'NONE')
    OR (complication_type_id IS NOT NULL AND severity <> 'NONE')),
  CONSTRAINT ck_fu_revision CHECK (revision_required = FALSE OR complication_type_id IS NOT NULL)
  -- visit_date >= surgery date is to be checked by a planned trigger (cross-table).
) ENGINE=InnoDB;

-- Implants a follow-up refers to (e.g. the loosened cup, the pacemaker checked
-- after a recall). Separate table instead of follow_up.item_id, because
-- item_id -> surgery_id would make follow_up only 2NF (transitive dependency).
CREATE TABLE follow_up_item (
  follow_up_id    INT UNSIGNED NOT NULL,
  item_id         INT UNSIGNED NOT NULL,
  CONSTRAINT pk_follow_up_item PRIMARY KEY (follow_up_id, item_id),
  CONSTRAINT fk_fui_follow_up FOREIGN KEY (follow_up_id)
    REFERENCES follow_up (follow_up_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_fui_item FOREIGN KEY (item_id)
    REFERENCES implant_item (item_id) ON UPDATE CASCADE ON DELETE RESTRICT
  -- "item was implanted in the follow-up's surgery": trigger below.
) ENGINE=InnoDB;

-- Integrity triggers that belong to the 3NF design above (all other
-- triggers: Database Logic role). The referenced item must have been
-- implanted in the surgery the follow-up documents.
DELIMITER //
CREATE TRIGGER trg_fui_same_surgery_ins BEFORE INSERT ON follow_up_item
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM follow_up f JOIN implant_item i ON i.surgery_id = f.surgery_id
                 WHERE f.follow_up_id = NEW.follow_up_id AND i.item_id = NEW.item_id) THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'follow_up_item: item was not implanted in the surgery of this follow-up';
  END IF;
END//
CREATE TRIGGER trg_fui_same_surgery_upd BEFORE UPDATE ON follow_up_item
FOR EACH ROW
BEGIN
  IF NOT EXISTS (SELECT 1 FROM follow_up f JOIN implant_item i ON i.surgery_id = f.surgery_id
                 WHERE f.follow_up_id = NEW.follow_up_id AND i.item_id = NEW.item_id) THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'follow_up_item: item was not implanted in the surgery of this follow-up';
  END IF;
END//
-- The same rule must survive later changes on the other two tables:
CREATE TRIGGER trg_fu_keep_surgery BEFORE UPDATE ON follow_up
FOR EACH ROW
BEGIN
  IF NOT (NEW.surgery_id <=> OLD.surgery_id)
     AND EXISTS (SELECT 1 FROM follow_up_item WHERE follow_up_id = OLD.follow_up_id) THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'follow_up: surgery cannot change while implants are referenced (follow_up_item)';
  END IF;
END//
CREATE TRIGGER trg_item_keep_surgery BEFORE UPDATE ON implant_item
FOR EACH ROW
BEGIN
  IF NOT (NEW.surgery_id <=> OLD.surgery_id)
     AND EXISTS (SELECT 1 FROM follow_up_item WHERE item_id = OLD.item_id) THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'implant_item: surgery cannot change while follow-ups reference this item';
  END IF;
END//
DELIMITER ;

-- ---------------------------------------------------------------------
-- 7. Recalls
-- ---------------------------------------------------------------------
CREATE TABLE recall (
  recall_id       INT UNSIGNED NOT NULL AUTO_INCREMENT,
  vendor_id       SMALLINT UNSIGNED NOT NULL,      -- issuing manufacturer
  reference_no    VARCHAR(30)  NOT NULL,           -- vendor / authority reference
  title           VARCHAR(200) NOT NULL,
  reason          TEXT         NOT NULL,
  recall_class    ENUM('I','II','III') NOT NULL,   -- I = most serious
  issued_date     DATE         NOT NULL,
  status          ENUM('OPEN','CLOSED') NOT NULL DEFAULT 'OPEN',
  closed_date     DATE         NULL,
  CONSTRAINT pk_recall PRIMARY KEY (recall_id),
  CONSTRAINT uq_recall_reference UNIQUE (vendor_id, reference_no),
  CONSTRAINT fk_recall_vendor FOREIGN KEY (vendor_id)
    REFERENCES vendor (vendor_id) ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT ck_recall_closed CHECK (
       (status = 'OPEN'   AND closed_date IS NULL)
    OR (status = 'CLOSED' AND closed_date IS NOT NULL AND closed_date >= issued_date))
) ENGINE=InnoDB;

CREATE TABLE recall_lot (
  recall_id       INT UNSIGNED NOT NULL,
  lot_id          INT UNSIGNED NOT NULL,
  CONSTRAINT pk_recall_lot PRIMARY KEY (recall_id, lot_id),
  CONSTRAINT fk_rl_recall FOREIGN KEY (recall_id)
    REFERENCES recall (recall_id) ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_rl_lot FOREIGN KEY (lot_id)
    REFERENCES lot (lot_id) ON UPDATE CASCADE ON DELETE RESTRICT
  -- "lot belongs to a product of the recalling vendor" is to be checked by a planned trigger.
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 8. Application users and audit trail
-- ---------------------------------------------------------------------
-- password_hash = SHA2(CONCAT(password_salt, password), 256), hex encoded.
CREATE TABLE app_user (
  user_id         INT UNSIGNED NOT NULL AUTO_INCREMENT,
  username        VARCHAR(50)  NOT NULL,
  password_hash   CHAR(64)     NOT NULL,
  password_salt   CHAR(32)     NOT NULL,
  app_role        ENUM('admin','surgeon','stock_clerk','quality_officer') NOT NULL,
  staff_id        INT UNSIGNED NULL,               -- 1:0..1 to staff
  is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
  created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login      DATETIME     NULL,
  CONSTRAINT pk_app_user PRIMARY KEY (user_id),
  CONSTRAINT uq_app_user_name UNIQUE (username),
  CONSTRAINT uq_app_user_staff UNIQUE (staff_id),
  CONSTRAINT fk_app_user_staff FOREIGN KEY (staff_id)
    REFERENCES staff (staff_id) ON UPDATE CASCADE ON DELETE SET NULL,
  CONSTRAINT ck_app_user_hash CHECK (password_hash REGEXP '^[0-9a-f]{64}$'),
  CONSTRAINT ck_app_user_name CHECK (username REGEXP '^[a-z0-9._]{3,50}$')
) ENGINE=InnoDB;

-- To be written only by (planned) audit triggers. Partitioned by year -> no foreign keys allowed,
-- and the partitioning column must be part of the primary key.
CREATE TABLE audit_log (
  audit_id        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  changed_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  table_name      VARCHAR(64)  NOT NULL,
  record_id       INT UNSIGNED NOT NULL,
  action          ENUM('INSERT','UPDATE','DELETE') NOT NULL,
  db_user         VARCHAR(100) NOT NULL,           -- CURRENT_USER()
  app_user_id     INT UNSIGNED NULL,               -- @app_user_id set by Flask
  old_data        JSON         NULL,
  new_data        JSON         NULL,
  CONSTRAINT pk_audit_log PRIMARY KEY (audit_id, changed_at),
  KEY ix_audit_record (table_name, record_id)
) ENGINE=InnoDB
PARTITION BY RANGE COLUMNS (changed_at) (
  PARTITION p2024 VALUES LESS THAN ('2025-01-01'),
  PARTITION p2025 VALUES LESS THAN ('2026-01-01'),
  PARTITION p2026 VALUES LESS THAN ('2027-01-01'),
  PARTITION p2027 VALUES LESS THAN ('2028-01-01'),
  PARTITION pmax  VALUES LESS THAN (MAXVALUE)
);

-- ---------------------------------------------------------------------
-- 9. Baseline secondary indexes (FK columns get indexes automatically).
--    Further tuning + EXPLAIN before/after: Performance role.
-- ---------------------------------------------------------------------
CREATE INDEX ix_lot_expiry        ON lot (expiry_date);
CREATE INDEX ix_surgery_or_time   ON surgery (or_id, start_time, end_time);
CREATE INDEX ix_surgery_start     ON surgery (start_time);
CREATE INDEX ix_item_status       ON implant_item (status);
CREATE INDEX ix_patient_name      ON patient (last_name, first_name);
CREATE INDEX ix_fu_visit          ON follow_up (visit_date);
