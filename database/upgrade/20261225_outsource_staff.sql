BEGIN;
SET LOCAL search_path = public;
SET LOCAL lock_timeout = '5s';
ALTER TABLE worker ADD COLUMN department_code TEXT;
UPDATE worker w SET department_code = s.department_code FROM workshop s WHERE w.workshop_code = s.code;
ALTER TABLE worker ALTER COLUMN department_code SET NOT NULL,
    ALTER COLUMN workshop_code DROP NOT NULL, DROP CONSTRAINT fk_worker_workshop_code;
ALTER TABLE process ALTER COLUMN workshop_code DROP NOT NULL;
CREATE INDEX idx_worker_department_code_code ON worker (department_code, code);
ALTER TABLE worker ADD CONSTRAINT fk_worker_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE worker ADD CONSTRAINT fk_worker_workshop_department FOREIGN KEY (workshop_code, department_code) REFERENCES workshop (code, department_code);
ALTER TABLE process ADD CONSTRAINT fk_process_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE worker ADD CONSTRAINT ck_worker_placement CHECK ((department_code = 'outsource') = (workshop_code IS NULL));
ALTER TABLE process ADD CONSTRAINT ck_process_placement CHECK ((department_code = 'outsource') = (workshop_code IS NULL));

CREATE OR REPLACE FUNCTION check_operation_stock_scope() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    material RECORD;
    task_scope RECORD;
    worker_department TEXT;
BEGIN
    SELECT product_code, version, edition INTO material FROM stock WHERE id = NEW.stock_id FOR KEY SHARE;
    SELECT product_code, version, edition INTO task_scope FROM operation_task WHERE id = NEW.task_id FOR SHARE;
    IF material IS NULL OR task_scope IS NULL OR
       ROW(material.product_code, material.version, material.edition) IS DISTINCT FROM
       ROW(task_scope.product_code, task_scope.version, task_scope.edition) THEN
        RAISE EXCEPTION 'Operation stock and task editions differ' USING ERRCODE = '23514';
    END IF;
    IF NEW.processing_worker_code IS NOT NULL THEN
        SELECT department_code INTO worker_department FROM worker WHERE code = NEW.processing_worker_code;
        IF worker_department IS DISTINCT FROM NEW.department_code THEN
            RAISE EXCEPTION 'Processing worker and custodian department differ' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF NEW.inspection_worker_code IS NOT NULL THEN
        SELECT shop.department_code INTO worker_department FROM worker
        JOIN workshop shop ON shop.code = worker.workshop_code
        WHERE worker.code = NEW.inspection_worker_code AND worker.pay_type = 'piece';
        IF worker_department IS DISTINCT FROM 'qc' OR NEW.department_code <> 'qc' THEN
            RAISE EXCEPTION 'Inspection holder must be an actual QC piece-rate worker' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_assignment_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    material RECORD;
    task_scope RECORD;
BEGIN
    SELECT department_code, process_set_id, product_code, version, edition INTO task_scope
    FROM operation_task WHERE id = NEW.task_id FOR SHARE;
    IF task_scope IS NULL OR NEW.process_set_id IS DISTINCT FROM task_scope.process_set_id THEN
        RAISE EXCEPTION 'Assignment differs from the selected task process set' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM process p JOIN worker w ON w.department_code = p.department_code
            AND w.workshop_code IS NOT DISTINCT FROM p.workshop_code
        WHERE w.code = NEW.worker_code AND p.code = NEW.process_code
            AND p.department_code = task_scope.department_code FOR SHARE OF p, w
    ) THEN
        RAISE EXCEPTION 'Assignment worker and process must match task department and workshop' USING ERRCODE = '23514';
    END IF;
    SELECT product_code, version, edition INTO material FROM stock WHERE id = NEW.output_stock_id;
    IF material IS NULL OR
       ROW(material.product_code, material.version, material.edition) IS DISTINCT FROM
       ROW(task_scope.product_code, task_scope.version, task_scope.edition) THEN
        RAISE EXCEPTION 'Assignment output edition differs from task' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_repair_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    origin inspection_result%ROWTYPE;
    expected_assignment TEXT;
BEGIN
    SELECT * INTO origin FROM inspection_result WHERE no = NEW.source_inspection_result_no FOR UPDATE;
    IF NOT FOUND OR origin.task_id <> NEW.task_id OR origin.stock_id <> NEW.output_stock_id OR
       NEW.quantity + (SELECT COALESCE(sum(quantity), 0) FROM repair
                       WHERE source_inspection_result_no = origin.no AND reversed_by IS NULL) > origin.repair_quantity THEN
        RAISE EXCEPTION 'Repair exceeds the rejected material' USING ERRCODE = '23514';
    END IF;
    SELECT assignment_no INTO expected_assignment FROM processing_record WHERE no = origin.processing_record_no;
    IF expected_assignment IS DISTINCT FROM NEW.assignment_no OR
       (NEW.assignment_no IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM assignment WHERE no = NEW.assignment_no AND process_code = NEW.process_code
       )) THEN
        RAISE EXCEPTION 'Repair must retain the original process assignment' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM process p JOIN worker w ON w.department_code = p.department_code
            AND w.workshop_code IS NOT DISTINCT FROM p.workshop_code
        JOIN operation_task t ON t.department_code = p.department_code
        WHERE w.code = NEW.worker_code AND p.code = NEW.process_code AND t.id = NEW.task_id FOR SHARE OF p, w
    ) THEN
        RAISE EXCEPTION 'Repair worker and process must match the task department' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;
COMMIT;
