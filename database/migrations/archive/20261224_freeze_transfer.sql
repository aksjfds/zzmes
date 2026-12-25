-- Apply once to the existing ZZMES database. No business rows are rewritten.
BEGIN;
SET LOCAL search_path TO public;
ALTER TABLE stock_progress ADD COLUMN freeze_task_id BIGINT;
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_freeze_task_id FOREIGN KEY (freeze_task_id) REFERENCES operation_task (id);
CREATE INDEX idx_stock_progress_freeze_task_id ON stock_progress (freeze_task_id) WHERE freeze_task_id IS NOT NULL;
ALTER TABLE inspection DROP CONSTRAINT ck_inspection_type;
ALTER TABLE inspection ADD CONSTRAINT ck_inspection_type CHECK ((inspection_type = 'process' AND processing_record_no IS NOT NULL AND task_id = qc_task_id) OR (inspection_type = 'main' AND task_id <> qc_task_id) OR (inspection_type = 'freeze' AND task_id = qc_task_id));

CREATE OR REPLACE FUNCTION check_stock_progress_scope() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    material RECORD;
    route_scope RECORD;
    task_scope RECORD;
BEGIN
    SELECT product_code, version, edition INTO material FROM stock WHERE id = NEW.stock_id FOR KEY SHARE;
    SELECT product_code, version, edition INTO route_scope FROM product_route WHERE id = NEW.route_id FOR SHARE;
    IF material IS NULL OR route_scope IS NULL OR
       ROW(material.product_code, material.version, material.edition) IS DISTINCT FROM
       ROW(route_scope.product_code, route_scope.version, route_scope.edition) THEN
        RAISE EXCEPTION 'Progress material and route editions differ' USING ERRCODE = '23514';
    END IF;
    IF NEW.freeze_task_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM operation_task t WHERE t.id = NEW.freeze_task_id AND t.plan_type = 'production'
          AND t.route_id = NEW.route_id AND t.department_code NOT IN ('qc', 'warehouse', 'purchase')
    ) THEN
        RAISE EXCEPTION 'Frozen stock must retain its production task' USING ERRCODE = '23514';
    END IF;
    IF NEW.process_task_id IS NOT NULL THEN
        SELECT product_code, version, edition INTO task_scope FROM operation_task
        WHERE id = NEW.process_task_id FOR SHARE;
        IF task_scope IS NULL OR
           ROW(task_scope.product_code, task_scope.version, task_scope.edition) IS DISTINCT FROM
           ROW(material.product_code, material.version, material.edition) THEN
            RAISE EXCEPTION 'Progress process task has a different edition' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_inspection_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.processing_record_no IS NOT NULL THEN
        PERFORM 1 FROM processing_record WHERE no = NEW.processing_record_no FOR UPDATE;
        IF EXISTS (SELECT 1 FROM inspection_result WHERE processing_record_no = NEW.processing_record_no AND reversed_by IS NULL) THEN
            RAISE EXCEPTION 'A completed result cannot acquire an inspection' USING ERRCODE = '23514';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM processing_record p
            LEFT JOIN assignment a ON a.no = p.assignment_no
            LEFT JOIN repair r ON r.no = p.repair_no
            LEFT JOIN inspection_result prior ON prior.no = r.source_inspection_result_no
            LEFT JOIN inspection i ON i.no = prior.inspection_no
            WHERE p.no = NEW.processing_record_no
              AND COALESCE(r.task_id, a.task_id) = NEW.task_id
              AND COALESCE(r.output_stock_id, a.output_stock_id) = NEW.stock_id
              AND COALESCE(r.quantity, a.quantity) = NEW.quantity
              AND (p.assignment_no IS NULL) = (NEW.inspection_type IN ('main', 'freeze'))
              AND (NEW.inspection_type <> 'freeze' OR i.inspection_type = 'freeze')
              AND (p.repair_no IS NULL OR (i.qc_task_id = NEW.qc_task_id AND i.qc_node_code = NEW.qc_node_code))
        ) THEN
            RAISE EXCEPTION 'Inspection differs from its actual execution' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF NEW.inspection_type = 'freeze' AND NEW.processing_record_no IS NULL AND NOT EXISTS (
        SELECT 1 FROM operation_task t JOIN production_plan_item pi ON pi.id = t.plan_id
        JOIN production_plan pp ON pp.no = pi.plan_no
        WHERE t.id = NEW.task_id AND t.plan_type = 'production' AND pi.frozen AND pp.status = 'published'
          AND t.department_code NOT IN ('qc', 'warehouse', 'purchase')
    ) THEN
        RAISE EXCEPTION 'Freeze inspection requires a frozen production item' USING ERRCODE = '23514';
    END IF;
    IF NEW.inspection_type = 'main' AND NOT EXISTS (
        SELECT 1 FROM operation_task q JOIN operation_task t
          ON t.plan_type = q.plan_type AND t.plan_id = q.plan_id AND t.route_id = q.route_id
        WHERE t.id = NEW.task_id AND q.id = NEW.qc_task_id AND q.department_code = 'qc'
          AND q.operation_node_code = NEW.qc_node_code
    ) THEN
        RAISE EXCEPTION 'Main inspection must match the QC task' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Role defaults are resolved by the permission catalog. Only migrate explicit grants.
UPDATE users SET permissions = concat_ws(',', permissions, 'material:freeze-transfer'), revision = revision + 1
WHERE department_code IN ('stamp','machining','polishing','assembly','outsource')
  AND role = 'production' AND position IN ('supervisor','clerk') AND deleted_at IS NULL
  AND 'grinding:main-inspection' = ANY(string_to_array(permissions, ','))
  AND NOT 'material:freeze-transfer' = ANY(string_to_array(permissions, ','));
COMMIT;
