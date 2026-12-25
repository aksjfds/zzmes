BEGIN;

LOCK TABLE users IN ACCESS EXCLUSIVE MODE;
DROP TRIGGER account_worker_reference ON users;
DROP FUNCTION check_account_worker_binding();
ALTER TABLE users DROP CONSTRAINT ck_users_is_system_8,
    DROP CONSTRAINT ck_users_position_9, DROP CONSTRAINT ck_users_position_10,
    DROP COLUMN worker_code;

DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM users WHERE department_code = 'qc');

-- Historical business references are protected by non-cascading foreign keys.
DO $$
DECLARE
    account_id BIGINT;
BEGIN
    FOR account_id IN SELECT id FROM users WHERE position = 'worker' LOOP
        BEGIN
            DELETE FROM users WHERE id = account_id;
        EXCEPTION WHEN foreign_key_violation THEN
            UPDATE users SET position = 'archived', enabled = FALSE, password_hash = NULL,
                permissions = NULL, deleted_at = COALESCE(deleted_at, CURRENT_TIMESTAMP),
                revision = revision + 1 WHERE id = account_id;
        END;
    END LOOP;
END;
$$;

ALTER TABLE users ADD CONSTRAINT ck_users_is_system_8 CHECK ((is_system AND position = 'administrator') OR (NOT is_system AND (position IN ('supervisor', 'clerk') OR (position = 'archived' AND deleted_at IS NOT NULL AND NOT enabled AND password_hash IS NULL AND permissions IS NULL))));

CREATE OR REPLACE FUNCTION check_worker_inspection_pay() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    actual_department TEXT;
BEGIN
    SELECT department_code INTO actual_department FROM workshop WHERE code = NEW.workshop_code FOR SHARE;
    IF actual_department = 'qc' AND NEW.pay_type <> 'piece' THEN
        RAISE EXCEPTION 'Inspection workers must be piece-rate workers' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION protect_workshop_inspection_binding() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.department_code = OLD.department_code THEN RETURN NEW; END IF;
    IF NEW.department_code = 'qc' AND
       EXISTS (SELECT 1 FROM worker WHERE workshop_code = OLD.code AND pay_type <> 'piece') THEN
        RAISE EXCEPTION 'A QC workshop cannot contain time-rate workers' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_inspection_result_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    expected_quantity BIGINT;
BEGIN
    PERFORM 1 FROM processing_record WHERE no = NEW.processing_record_no FOR UPDATE;
    IF NEW.inspection_no IS NULL THEN
        SELECT COALESCE(r.quantity, a.quantity) INTO expected_quantity
        FROM processing_record p JOIN assignment a ON a.no = p.assignment_no
        LEFT JOIN repair r ON r.no = p.repair_no
        LEFT JOIN inspection_result prior ON prior.no = r.source_inspection_result_no
        WHERE p.no = NEW.processing_record_no AND a.task_id = NEW.task_id AND a.output_stock_id = NEW.stock_id
          AND prior.inspection_no IS NULL AND NOT EXISTS (
              SELECT 1 FROM inspection WHERE processing_record_no = p.no AND reversed_by IS NULL
          );
    ELSE
        SELECT i.received_quantity INTO expected_quantity
        FROM quality_assignment q JOIN inspection i ON i.no = q.inspection_no
        JOIN users u ON u.id = NEW.created_by AND u.enabled AND u.deleted_at IS NULL
          AND u.role = 'production' AND u.department_code = 'qc' AND u.position IN ('supervisor', 'clerk')
        WHERE q.no = NEW.quality_assignment_no AND i.no = NEW.inspection_no
          AND i.task_id = NEW.task_id AND i.stock_id = NEW.stock_id
          AND i.processing_record_no IS NOT DISTINCT FROM NEW.processing_record_no FOR SHARE OF u;
    END IF;
    IF expected_quantity IS DISTINCT FROM
       NEW.passed_quantity + NEW.repair_quantity + NEW.scrap_quantity + NEW.lost_quantity THEN
        RAISE EXCEPTION 'Result must match the execution, inspection, operator and full quantity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

COMMIT;
