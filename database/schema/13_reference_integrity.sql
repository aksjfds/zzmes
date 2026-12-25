-- 单职责引用检查；不解析流程图，不累计库存，不选择业务节点。

-- A supplement always refers to a released, non-supplement production plan.
CREATE FUNCTION check_production_plan_source() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.source_plan_no IS DISTINCT FROM OLD.source_plan_no THEN
            RAISE EXCEPTION 'A production plan cannot change its source' USING ERRCODE = '23514';
        END IF;
        IF NEW.status NOT IN ('published', 'completed') AND OLD.status IN ('published', 'completed')
            AND EXISTS (SELECT 1 FROM production_plan WHERE source_plan_no = OLD.no) THEN
            RAISE EXCEPTION 'A supplement references this production plan' USING ERRCODE = '23503';
        END IF;
    ELSIF NEW.source_plan_no IS NOT NULL THEN
        PERFORM 1 FROM production_plan
        WHERE no = NEW.source_plan_no AND source_plan_no IS NULL AND status IN ('published', 'completed')
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Invalid supplement source plan' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

-- Preserve exact order item and product identity across supplemental plan lines.
CREATE FUNCTION check_production_item_source() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    parent_no TEXT;
BEGIN
    IF TG_OP = 'UPDATE' AND EXISTS (
        SELECT 1 FROM production_plan_item WHERE source_plan_item_id = OLD.id
    ) THEN
        RAISE EXCEPTION 'A supplement references this plan item' USING ERRCODE = '23503';
    END IF;
    SELECT source_plan_no INTO parent_no FROM production_plan WHERE no = NEW.plan_no;
    IF parent_no IS NULL THEN
        IF NEW.source_plan_item_id IS NOT NULL THEN
            RAISE EXCEPTION 'An ordinary plan item cannot have a source' USING ERRCODE = '23514';
        END IF;
    ELSE
        PERFORM 1 FROM production_plan_item
        WHERE id = NEW.source_plan_item_id AND plan_no = parent_no AND source_plan_item_id IS NULL
          AND order_item_id = NEW.order_item_id AND product_code = NEW.product_code
          AND version = NEW.version AND edition = NEW.edition
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Invalid supplement source item' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect the polymorphic plan-item reference and manual-QC identity.
CREATE FUNCTION check_task_plan_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source_row RECORD;
    selected_qc TEXT;
BEGIN
    IF NEW.plan_type = 'production' THEN
        SELECT product_code, version, edition INTO source_row FROM production_plan_item
        WHERE id = NEW.plan_id FOR SHARE;
    ELSIF NEW.plan_type = 'stocking' THEN
        SELECT product_code, version, edition INTO source_row FROM stocking_plan_item
        WHERE id = NEW.plan_id FOR SHARE;
    ELSE
        RAISE EXCEPTION 'Unknown plan type' USING ERRCODE = '23514';
    END IF;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Missing plan item %/%', NEW.plan_type, NEW.plan_id USING ERRCODE = '23503';
    END IF;
    IF ROW(NEW.product_code, NEW.version, NEW.edition) IS DISTINCT FROM
       ROW(source_row.product_code, source_row.version, source_row.edition) THEN
        RAISE EXCEPTION 'Task edition differs from its plan item' USING ERRCODE = '23514';
    END IF;
    IF NEW.preparation_qc_node_code IS NOT NULL THEN
        IF NEW.plan_type <> 'stocking' THEN
            RAISE EXCEPTION 'Only stocking items can provide a manual QC task' USING ERRCODE = '23514';
        END IF;
        SELECT qc_node_code INTO selected_qc FROM stocking_plan_item WHERE id = NEW.plan_id;
        IF selected_qc IS DISTINCT FROM NEW.preparation_qc_node_code THEN
            RAISE EXCEPTION 'Manual QC task differs from its stocking item' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

-- Reverse protection for both polymorphic plan-item parents.
CREATE FUNCTION protect_plan_item_identity() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF TG_OP = 'UPDATE' AND (to_jsonb(NEW) - ARRAY['quantity', 'frozen']) =
                           (to_jsonb(OLD) - ARRAY['quantity', 'frozen']) THEN
        RETURN NEW;
    END IF;
    IF EXISTS (SELECT 1 FROM operation_task WHERE plan_type = TG_ARGV[0] AND plan_id = OLD.id) THEN
        RAISE EXCEPTION 'A task references this plan-item identity' USING ERRCODE = '23503';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$function$;

-- Protect the polymorphic organization scope without interpreting a route.
CREATE FUNCTION check_processing_scope() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    PERFORM 1 FROM product_operation_node n
    WHERE n.department_code = NEW.department_code
      AND n.department_code NOT IN ('qc', 'warehouse')
      AND n.workshop_code IS NULL
      AND ((NEW.scope_kind = 'department' AND NEW.scope_code = n.department_code AND n.group_code IS NULL)
        OR (NEW.scope_kind = 'group' AND NEW.scope_code = n.group_code))
    FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Process set requires a matching department or group operation' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Reverse protection of process set department/group references.
CREATE FUNCTION protect_processing_scope_parent() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.code = OLD.code AND
       (to_jsonb(NEW)->>'department_code') IS NOT DISTINCT FROM (to_jsonb(OLD)->>'department_code') THEN
        RETURN NEW;
    END IF;
    IF EXISTS (SELECT 1 FROM process_set WHERE scope_kind = TG_ARGV[0] AND scope_code = OLD.code) THEN
        RAISE EXCEPTION 'A process set references this organization scope' USING ERRCODE = '23503';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$function$;

-- Keep QC worker pay valid when workers change.
CREATE FUNCTION check_worker_inspection_pay() RETURNS TRIGGER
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

-- Reverse pay protection when a workshop department changes.
CREATE FUNCTION protect_workshop_inspection_binding() RETURNS TRIGGER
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

-- Protect stock/progress/route/task edition consistency.
CREATE FUNCTION check_stock_progress_scope() RETURNS TRIGGER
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

-- Validate balance references while allowing internal QC and assembly inputs.
CREATE FUNCTION check_operation_stock_scope() RETURNS TRIGGER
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

-- Protect assignment task/set/process/worker/output references.
CREATE FUNCTION check_assignment_reference() RETURNS TRIGGER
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

-- Bind repairs to the rejected material and cap the sum of split repairs.
CREATE FUNCTION check_repair_reference() RETURNS TRIGGER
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
    -- 末道工艺可直接送主流程 QC。此时加工记录用于追溯，返修仍按主流程物料办理。
    SELECT p.assignment_no INTO expected_assignment
    FROM processing_record p LEFT JOIN inspection i ON i.no = origin.inspection_no
    WHERE p.no = origin.processing_record_no AND (origin.inspection_no IS NULL OR i.inspection_type = 'process');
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

-- Protect optional common prior-progress identity without merging source histories.
CREATE FUNCTION check_processing_record_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    expected_stock BIGINT;
    actual_stock BIGINT;
BEGIN
    IF NEW.repair_no IS NOT NULL THEN
        SELECT output_stock_id INTO expected_stock FROM repair
        WHERE no = NEW.repair_no AND assignment_no IS NOT DISTINCT FROM NEW.assignment_no;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Record must retain the actual repair identity' USING ERRCODE = '23514';
        END IF;
    ELSE
        SELECT output_stock_id INTO expected_stock FROM assignment WHERE no = NEW.assignment_no;
    END IF;
    IF NEW.prior_progress_id IS NOT NULL THEN
        SELECT stock_id INTO actual_stock FROM stock_progress WHERE id = NEW.prior_progress_id;
        IF actual_stock IS NULL OR actual_stock IS DISTINCT FROM expected_stock THEN
            RAISE EXCEPTION 'Prior progress belongs to a different target material' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

-- Validate a completed process against the selected set, if any.
CREATE FUNCTION check_progress_process_member() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    set_key BIGINT;
BEGIN
    SELECT process_set_id INTO set_key FROM operation_task WHERE id = NEW.task_id FOR SHARE;
    IF set_key IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM process_set_member WHERE process_set_id = set_key AND process_code = NEW.process_code
    ) THEN
        RAISE EXCEPTION 'Completed process is outside the selected set' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Process inspections and main rechecks consume one complete execution.
CREATE FUNCTION check_inspection_reference() RETURNS TRIGGER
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
            LEFT JOIN process_set_member m ON m.process_set_id = a.process_set_id AND m.process_code = a.process_code
            LEFT JOIN repair r ON r.no = p.repair_no
            LEFT JOIN inspection_result prior ON prior.no = r.source_inspection_result_no
            LEFT JOIN inspection i ON i.no = prior.inspection_no
            WHERE p.no = NEW.processing_record_no
              AND COALESCE(r.task_id, a.task_id) = NEW.task_id
              AND COALESCE(r.output_stock_id, a.output_stock_id) = NEW.stock_id
              AND COALESCE(r.quantity, a.quantity) = NEW.quantity
              AND (
                  (NEW.inspection_type = 'process' AND p.assignment_no IS NOT NULL
                   AND (a.process_set_id IS NULL OR m.inspection_after = NEW.qc_node_code))
                  OR (p.assignment_no IS NULL AND NEW.inspection_type = i.inspection_type
                      AND NEW.inspection_type IN ('main', 'freeze'))
                  OR (NEW.inspection_type = 'main' AND p.repair_no IS NULL AND m.inspection_after IS NULL
                      AND m.process_set_id IS NOT NULL AND NOT EXISTS (
                          SELECT 1 FROM process_set_member later
                          WHERE later.process_set_id = m.process_set_id AND later.step_no > m.step_no
                      ))
              )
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

-- Validate the one inspector's actual workshop and pay category.
CREATE FUNCTION check_quality_assignment_worker() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    expected_shop TEXT;
    actual_shop TEXT;
    actual_pay TEXT;
BEGIN
    SELECT inspection_workshop_code INTO expected_shop FROM inspection WHERE no = NEW.inspection_no;
    SELECT workshop_code, pay_type INTO actual_shop, actual_pay FROM worker WHERE code = NEW.inspector_worker_code FOR SHARE;
    IF actual_shop IS NULL OR actual_shop IS DISTINCT FROM expected_shop OR actual_pay <> 'piece' THEN
        RAISE EXCEPTION 'Inspector must be a piece-rate worker from the actual QC workshop' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect result/inspection/account references without duplicating permission logic.
CREATE FUNCTION check_inspection_result_reference() RETURNS TRIGGER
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
          AND (a.process_set_id IS NULL OR EXISTS (
              SELECT 1 FROM process_set_member m WHERE m.process_set_id = a.process_set_id
                AND m.process_code = a.process_code AND m.inspection_after = 'self'
          ))
          AND (prior.inspection_no IS NULL OR EXISTS (
              SELECT 1 FROM inspection i WHERE i.no = prior.inspection_no AND i.inspection_type = 'process'
          ))
          AND NOT EXISTS (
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

-- Protect ordinary-dispatch and repair main-material source scope.
CREATE FUNCTION check_assignment_source_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    expected_task BIGINT;
    expected_stock BIGINT;
    source_row RECORD;
BEGIN
    IF TG_TABLE_NAME = 'assignment_item' THEN
        SELECT task_id INTO expected_task FROM assignment WHERE no = NEW.assignment_no;
    ELSE
        SELECT task_id, output_stock_id INTO expected_task, expected_stock FROM repair WHERE no = NEW.repair_no;
    END IF;
    SELECT task_id, stock_id INTO source_row FROM stock_in_operation WHERE id = NEW.source_stock_in_operation_id;
    IF source_row IS NULL OR source_row.task_id IS DISTINCT FROM expected_task OR
       (expected_stock IS NOT NULL AND source_row.stock_id <> expected_stock) THEN
        RAISE EXCEPTION 'Execution material source belongs to another task or target material' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect handoff sender, receiver, target edition and per-request-line references.
CREATE FUNCTION check_move_line_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    head material_move%ROWTYPE;
    source_department TEXT;
    source_quality TEXT;
    source_material RECORD;
    target_material RECORD;
    expected_department TEXT;
    request_row RECORD;
    material RECORD;
    task_scope RECORD;
BEGIN
    SELECT * INTO head FROM material_move WHERE no = NEW.move_no;
    IF NEW.source_stock_in_operation_id IS NOT NULL THEN
        SELECT department_code, quality_status INTO source_department, source_quality FROM stock_in_operation WHERE id = NEW.source_stock_in_operation_id;
    ELSE
        SELECT b.department_code, s.quality_status INTO source_department, source_quality FROM stock_in_warehouse s
        JOIN warehouse_bin b ON b.code = s.warehouse_code WHERE s.id = NEW.source_stock_in_warehouse_id;
    END IF;
    IF source_department IS DISTINCT FROM head.from_department_code THEN
        RAISE EXCEPTION 'Handoff sender differs from actual material custodian' USING ERRCODE = '23514';
    END IF;
    SELECT s.product_code, s.version, s.edition, m.item_kind INTO source_material
    FROM stock s JOIN product_material m ON m.product_code = s.product_code
        AND m.version = s.version AND m.item_code = s.item_code WHERE s.id = NEW.stock_id;
    SELECT s.product_code, s.version, s.edition, m.item_kind INTO target_material
    FROM stock s JOIN product_material m ON m.product_code = s.product_code
        AND m.version = s.version AND m.item_code = s.item_code WHERE s.id = NEW.target_stock_id;
    IF source_material IS NULL OR target_material IS NULL OR
       ROW(source_material.product_code, source_material.version, source_material.edition) IS DISTINCT FROM
       ROW(target_material.product_code, target_material.version, target_material.edition) THEN
        RAISE EXCEPTION 'Handoff source and target material editions differ' USING ERRCODE = '23514';
    END IF;
    IF NEW.target_stock_id <> NEW.stock_id AND (
       head.move_type <> 'warehouse_in' OR NEW.target_warehouse_code IS NULL OR
       source_material.item_kind <> 'assembly' OR target_material.item_kind <> 'finished' OR source_quality <> 'passed'
    ) THEN
        RAISE EXCEPTION 'Only qualified final-assembly warehouse receipt can change to finished identity'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.target_task_id IS NOT NULL THEN
        SELECT product_code, version, edition, department_code INTO task_scope
        FROM operation_task WHERE id = NEW.target_task_id FOR SHARE;
        SELECT product_code, version, edition INTO material FROM stock WHERE id = NEW.stock_id;
        IF task_scope IS NULL OR material IS NULL OR
           ROW(task_scope.product_code, task_scope.version, task_scope.edition) IS DISTINCT FROM
           ROW(material.product_code, material.version, material.edition) THEN
            RAISE EXCEPTION 'Handoff target task has a different edition' USING ERRCODE = '23514';
        END IF;
        expected_department := task_scope.department_code;
    ELSE
        SELECT department_code INTO expected_department FROM warehouse_bin WHERE code = NEW.target_warehouse_code;
    END IF;
    IF expected_department IS DISTINCT FROM head.to_department_code THEN
        RAISE EXCEPTION 'Handoff receiver differs from target scope' USING ERRCODE = '23514';
    END IF;
    IF head.request_no IS NOT NULL THEN
        SELECT i.request_no, i.stock_in_warehouse_id, i.quantity, r.warehouse_code, r.target_task_id INTO request_row
        FROM material_request_item i JOIN material_request r ON r.no = i.request_no WHERE i.id = NEW.request_item_id;
        IF request_row IS NULL OR request_row.request_no IS DISTINCT FROM head.request_no OR
           request_row.stock_in_warehouse_id IS DISTINCT FROM NEW.source_stock_in_warehouse_id OR
           NEW.quantity > request_row.quantity OR
           request_row.target_task_id IS DISTINCT FROM NEW.target_task_id THEN
            RAISE EXCEPTION 'Handoff line differs from its request item' USING ERRCODE = '23514';
        END IF;
    ELSIF NEW.request_item_id IS NOT NULL THEN
        RAISE EXCEPTION 'Only requisition handoffs can reference request items' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect the one-source-warehouse request relation.
CREATE FUNCTION check_request_item_warehouse() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    requested_warehouse TEXT;
    actual_warehouse TEXT;
BEGIN
    SELECT warehouse_code INTO requested_warehouse FROM material_request WHERE no = NEW.request_no;
    SELECT warehouse_code INTO actual_warehouse FROM stock_in_warehouse WHERE id = NEW.stock_in_warehouse_id;
    IF actual_warehouse IS NULL OR actual_warehouse IS DISTINCT FROM requested_warehouse THEN
        RAISE EXCEPTION 'Requested stock is not in the selected warehouse' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect actual finished-stock identity without warehouse-type flags.
CREATE FUNCTION check_sales_stock_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    material RECORD;
BEGIN
    SELECT s.product_code, s.version, s.edition, m.item_kind, w.quality_status INTO material
    FROM stock_in_warehouse w JOIN stock s ON s.id = w.stock_id
    JOIN product_material m ON m.product_code = s.product_code AND m.version = s.version AND m.item_code = s.item_code
    WHERE w.id = NEW.stock_in_warehouse_id;
    IF material IS NULL OR material.item_kind <> 'finished' OR material.quality_status <> 'passed' OR
       ROW(material.product_code, material.version, material.edition) IS DISTINCT FROM
       ROW(NEW.product_code, NEW.version, NEW.edition) THEN
        RAISE EXCEPTION 'Sales line must reference qualified finished stock of its selected edition' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Bound the projection to its immutable positive receipt, without replaying history.
CREATE FUNCTION check_source_balance_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.remaining_quantity <= OLD.remaining_quantity THEN
        RETURN NEW;
    END IF;
    SELECT * INTO source FROM operation_ledger_line WHERE id = NEW.source_ledger_line_id;
    IF source.quantity_delta IS NULL OR source.quantity_delta <= 0 OR
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id, source.stock_in_document_id) IS DISTINCT FROM
       ROW(NEW.stock_in_operation_id, NEW.stock_in_warehouse_id, NEW.stock_in_document_id) OR
       NEW.remaining_quantity > source.quantity_delta THEN
        RAISE EXCEPTION 'Source projection must reference its real physical credit' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- A movement line must be posted in full at document creation.
CREATE FUNCTION check_document_line_quantity() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.quantity IS DISTINCT FROM (SELECT sum(quantity) FROM stock_in_document_item WHERE move_line_id = NEW.id) THEN
        RAISE EXCEPTION 'Document items must cover the entire move line' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Validate only final positive result outputs after same-operation conversion completes.
CREATE FUNCTION check_result_output_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    actual_line operation_ledger_line%ROWTYPE;
    result_row inspection_result%ROWTYPE;
    balance stock_in_operation%ROWTYPE;
    expected_stock BIGINT;
    expected_task BIGINT;
BEGIN
    SELECT * INTO actual_line FROM operation_ledger_line WHERE id = NEW.ledger_line_id;
    SELECT * INTO result_row FROM inspection_result WHERE no = NEW.inspection_result_no;
    SELECT * INTO balance FROM stock_in_operation WHERE id = actual_line.stock_in_operation_id;
    expected_stock := result_row.stock_id;
    SELECT qc_task_id INTO expected_task FROM inspection WHERE no = result_row.inspection_no;
    expected_task := COALESCE(expected_task, result_row.task_id);
    IF actual_line.quantity_delta IS NULL OR actual_line.quantity_delta <= 0 OR
       actual_line.ledger_no IS DISTINCT FROM result_row.created_ledger_no OR
       balance.id IS NULL OR balance.stock_id IS DISTINCT FROM expected_stock OR
       balance.task_id IS DISTINCT FROM expected_task OR balance.quality_status IS DISTINCT FROM NEW.result_type OR
       balance.processing_worker_code IS NOT NULL OR balance.inspection_worker_code IS NOT NULL OR EXISTS (
           SELECT 1 FROM material_stock_consumption c JOIN operation_ledger_line debit ON debit.id = c.consumer_ledger_line_id
           WHERE c.source_ledger_line_id = NEW.ledger_line_id AND debit.ledger_no = actual_line.ledger_no
       ) THEN
        RAISE EXCEPTION 'Inspection output must be a final physical result of this operation' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Validate the inspection document and its material lines without choosing a QC node.
CREATE FUNCTION check_inspection_source_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.quantity IS DISTINCT FROM (SELECT sum(quantity) FROM inspection_source WHERE inspection_no = NEW.no)
       OR EXISTS (
           SELECT 1 FROM inspection_source s
           JOIN operation_ledger_line l ON l.id = s.source_ledger_line_id
           JOIN stock_in_operation b ON b.id = s.stock_in_operation_id
           WHERE s.inspection_no = NEW.no AND (l.stock_in_operation_id IS DISTINCT FROM b.id OR
                 b.task_id <> NEW.task_id OR b.stock_id <> NEW.stock_id OR l.quantity_delta < s.quantity)
       ) THEN
        RAISE EXCEPTION 'Inspection sources do not match the submitted material' USING ERRCODE = '23514';
    END IF;
    IF NEW.quantity IS DISTINCT FROM (SELECT sum(quantity) FROM stock_in_document_item WHERE inspection_no = NEW.no) THEN
        RAISE EXCEPTION 'Inspection document items must cover the entire quantity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Claim one result category for one whole handoff while allowing multiple source lines.
CREATE FUNCTION protect_result_transfer_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.inspection_result_no IS NULL THEN RETURN NEW; END IF;
    PERFORM 1 FROM inspection_result WHERE no = NEW.inspection_result_no FOR UPDATE;
    IF EXISTS (
        SELECT 1 FROM material_move_line
        WHERE inspection_result_no = NEW.inspection_result_no AND result_type = NEW.result_type
          AND move_no <> NEW.move_no AND reversed_by IS NULL
    ) THEN
        RAISE EXCEPTION 'This complete result category already has another handoff' USING ERRCODE = '23505';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER task_plan_reference
BEFORE INSERT OR UPDATE OF plan_type, plan_id, product_code, version, edition, preparation_qc_node_code ON operation_task
FOR EACH ROW EXECUTE FUNCTION check_task_plan_reference();

CREATE TRIGGER production_plan_source
BEFORE INSERT OR UPDATE OF source_plan_no, status ON production_plan
FOR EACH ROW EXECUTE FUNCTION check_production_plan_source();

CREATE TRIGGER production_item_source
BEFORE INSERT OR UPDATE OF plan_no, source_plan_item_id, order_item_id, product_code, version, edition ON production_plan_item
FOR EACH ROW EXECUTE FUNCTION check_production_item_source();

CREATE TRIGGER production_item_identity
BEFORE UPDATE OR DELETE ON production_plan_item
FOR EACH ROW EXECUTE FUNCTION protect_plan_item_identity('production');

CREATE TRIGGER stocking_item_identity
BEFORE UPDATE OR DELETE ON stocking_plan_item
FOR EACH ROW EXECUTE FUNCTION protect_plan_item_identity('stocking');

CREATE TRIGGER processing_scope_reference
BEFORE INSERT OR UPDATE OF scope_kind, scope_code, department_code ON process_set
FOR EACH ROW EXECUTE FUNCTION check_processing_scope();

CREATE TRIGGER scope_parent_department
BEFORE UPDATE OR DELETE ON department
FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('department');

CREATE TRIGGER scope_parent_group
BEFORE UPDATE OR DELETE ON "group"
FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('group');

CREATE TRIGGER worker_inspection_pay
BEFORE INSERT OR UPDATE OF workshop_code, pay_type ON worker
FOR EACH ROW EXECUTE FUNCTION check_worker_inspection_pay();

CREATE TRIGGER workshop_inspection_binding
BEFORE UPDATE OF department_code ON workshop
FOR EACH ROW EXECUTE FUNCTION protect_workshop_inspection_binding();

CREATE TRIGGER stock_progress_scope
BEFORE INSERT ON stock_progress
FOR EACH ROW EXECUTE FUNCTION check_stock_progress_scope();

CREATE TRIGGER operation_stock_scope
BEFORE INSERT ON stock_in_operation
FOR EACH ROW EXECUTE FUNCTION check_operation_stock_scope();

CREATE TRIGGER assignment_reference
BEFORE INSERT ON assignment
FOR EACH ROW EXECUTE FUNCTION check_assignment_reference();

CREATE TRIGGER repair_reference
BEFORE INSERT ON repair
FOR EACH ROW EXECUTE FUNCTION check_repair_reference();

CREATE TRIGGER processing_record_reference
BEFORE INSERT ON processing_record
FOR EACH ROW EXECUTE FUNCTION check_processing_record_reference();

CREATE TRIGGER progress_process_member
BEFORE INSERT ON stock_progress_process
FOR EACH ROW EXECUTE FUNCTION check_progress_process_member();

CREATE TRIGGER inspection_reference
BEFORE INSERT ON inspection
FOR EACH ROW EXECUTE FUNCTION check_inspection_reference();

CREATE TRIGGER quality_assignment_worker
BEFORE INSERT ON quality_assignment
FOR EACH ROW EXECUTE FUNCTION check_quality_assignment_worker();

CREATE TRIGGER inspection_result_reference
BEFORE INSERT ON inspection_result
FOR EACH ROW EXECUTE FUNCTION check_inspection_result_reference();

CREATE TRIGGER assignment_source_reference
BEFORE INSERT ON assignment_item
FOR EACH ROW EXECUTE FUNCTION check_assignment_source_reference();

CREATE TRIGGER repair_source_reference
BEFORE INSERT ON repair_source
FOR EACH ROW EXECUTE FUNCTION check_assignment_source_reference();

CREATE TRIGGER move_line_reference
BEFORE INSERT ON material_move_line
FOR EACH ROW EXECUTE FUNCTION check_move_line_reference();

CREATE TRIGGER request_item_warehouse
BEFORE INSERT ON material_request_item
FOR EACH ROW EXECUTE FUNCTION check_request_item_warehouse();

CREATE TRIGGER sales_stock_reference
BEFORE INSERT ON sales_shipment_line
FOR EACH ROW EXECUTE FUNCTION check_sales_stock_reference();

CREATE TRIGGER source_balance_reference
BEFORE INSERT OR UPDATE OF remaining_quantity ON stock_source_balance
FOR EACH ROW EXECUTE FUNCTION check_source_balance_reference();

CREATE CONSTRAINT TRIGGER document_line_quantity
AFTER INSERT ON material_move_line
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_document_line_quantity();

CREATE CONSTRAINT TRIGGER result_output_reference
AFTER INSERT ON inspection_result_output
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_result_output_reference();

CREATE CONSTRAINT TRIGGER inspection_source_reference
AFTER INSERT ON inspection
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_inspection_source_reference();

CREATE TRIGGER result_transfer_reference
BEFORE INSERT ON material_move_line
FOR EACH ROW EXECUTE FUNCTION protect_result_transfer_reference();
