BEGIN;
ALTER TABLE process ADD COLUMN group_code TEXT, DROP CONSTRAINT ck_process_placement;
ALTER TABLE process ADD CONSTRAINT ck_process_placement CHECK ((department_code = 'outsource' AND workshop_code IS NULL AND group_code IS NULL) OR (department_code <> 'outsource' AND num_nonnulls(workshop_code, group_code) = 1)), ADD CONSTRAINT fk_process_group_department FOREIGN KEY (group_code, department_code) REFERENCES "group" (code, department_code);
CREATE INDEX idx_process_group_department ON process (group_code, department_code);
INSERT INTO process (code, name, department_code, group_code)
VALUES ('P-ASSEMBLY-01', '组装', 'assembly', 'G-ASSEMBLY');
UPDATE process SET enabled = false WHERE department_code = 'assembly'
    AND code IN ('P-ASSEMBLY1-01', 'P-ASSEMBLY2-01', 'P-ASSEMBLY3-01') AND name = '组装';
DELETE FROM process p WHERE p.department_code = 'assembly' AND p.name = '组装'
    AND p.code IN ('P-ASSEMBLY1-01', 'P-ASSEMBLY2-01', 'P-ASSEMBLY3-01')
    AND NOT EXISTS (SELECT FROM process_set_member WHERE process_code = p.code)
    AND NOT EXISTS (SELECT FROM assignment WHERE process_code = p.code)
    AND NOT EXISTS (SELECT FROM repair WHERE process_code = p.code)
    AND NOT EXISTS (SELECT FROM stock_progress_process WHERE process_code = p.code);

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
            AND ((p.group_code IS NULL AND w.workshop_code IS NOT DISTINCT FROM p.workshop_code)
                OR EXISTS (SELECT 1 FROM workshop ws WHERE ws.code = w.workshop_code
                           AND ws.group_code = p.group_code AND ws.department_code = p.department_code))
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
            AND ((p.group_code IS NULL AND w.workshop_code IS NOT DISTINCT FROM p.workshop_code)
                OR EXISTS (SELECT 1 FROM workshop ws WHERE ws.code = w.workshop_code
                           AND ws.group_code = p.group_code AND ws.department_code = p.department_code))
        JOIN operation_task t ON t.department_code = p.department_code
        WHERE w.code = NEW.worker_code AND p.code = NEW.process_code AND t.id = NEW.task_id FOR SHARE OF p, w
    ) THEN
        RAISE EXCEPTION 'Repair worker and process must match the task department' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

WITH created AS (
    INSERT INTO process_set (scope_kind, scope_code, department_code, product_code, set_version)
    SELECT DISTINCT 'group', 'G-ASSEMBLY', 'assembly', product_code, '默认组装'
    FROM operation_task WHERE operation_node_code = 'OP-ASSEMBLY' AND process_set_id IS NULL
    RETURNING id
)
INSERT INTO process_set_member (process_set_id, process_code, unit_price, step_no)
SELECT id, 'P-ASSEMBLY-01', 0.00, 1 FROM created;

UPDATE operation_task t SET process_set_id = s.id FROM process_set s
WHERE t.operation_node_code = 'OP-ASSEMBLY' AND t.process_set_id IS NULL
  AND NOT EXISTS (SELECT FROM assignment WHERE task_id = t.id)
  AND NOT EXISTS (SELECT FROM repair WHERE task_id = t.id)
  AND s.product_code = t.product_code AND s.scope_kind = 'group'
  AND s.scope_code = 'G-ASSEMBLY' AND s.set_version = '默认组装';
COMMIT;
