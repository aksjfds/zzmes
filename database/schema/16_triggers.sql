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
          AND finishing_code = NEW.finishing_code AND version = NEW.version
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
        SELECT product_code, finishing_code, version INTO source_row FROM production_plan_item
        WHERE id = NEW.plan_id FOR SHARE;
    ELSIF NEW.plan_type = 'stocking' THEN
        SELECT product_code, finishing_code, version INTO source_row FROM stocking_plan_item
        WHERE id = NEW.plan_id FOR SHARE;
    ELSE
        RAISE EXCEPTION 'Unknown plan type' USING ERRCODE = '23514';
    END IF;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Missing plan item %/%', NEW.plan_type, NEW.plan_id USING ERRCODE = '23503';
    END IF;
    IF ROW(NEW.product_code, NEW.finishing_code, NEW.version) IS DISTINCT FROM
       ROW(source_row.product_code, source_row.finishing_code, source_row.version) THEN
        RAISE EXCEPTION 'Task version differs from its plan item' USING ERRCODE = '23514';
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

-- Protect stock/progress/route/task version consistency.
CREATE FUNCTION check_stock_progress_scope() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    material RECORD;
    route_scope RECORD;
    task_scope RECORD;
BEGIN
    SELECT product_code, finishing_code, version INTO material FROM stock WHERE id = NEW.stock_id FOR KEY SHARE;
    SELECT product_code, finishing_code, version INTO route_scope FROM product_route WHERE id = NEW.route_id FOR SHARE;
    IF material IS NULL OR route_scope IS NULL OR
       ROW(material.product_code, material.finishing_code, material.version) IS DISTINCT FROM
       ROW(route_scope.product_code, route_scope.finishing_code, route_scope.version) THEN
        RAISE EXCEPTION 'Progress material and route versions differ' USING ERRCODE = '23514';
    END IF;
    IF NEW.freeze_task_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM operation_task t WHERE t.id = NEW.freeze_task_id AND t.plan_type = 'production'
          AND t.route_id = NEW.route_id AND t.department_code NOT IN ('qc', 'warehouse', 'purchase')
    ) THEN
        RAISE EXCEPTION 'Frozen stock must retain its production task' USING ERRCODE = '23514';
    END IF;
    IF NEW.process_task_id IS NOT NULL THEN
        SELECT product_code, finishing_code, version INTO task_scope FROM operation_task
        WHERE id = NEW.process_task_id FOR SHARE;
        IF task_scope IS NULL OR
           ROW(task_scope.product_code, task_scope.finishing_code, task_scope.version) IS DISTINCT FROM
           ROW(material.product_code, material.finishing_code, material.version) THEN
            RAISE EXCEPTION 'Progress process task has a different version' USING ERRCODE = '23514';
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
    SELECT product_code, finishing_code, version INTO material FROM stock WHERE id = NEW.stock_id FOR KEY SHARE;
    SELECT product_code, finishing_code, version INTO task_scope FROM operation_task WHERE id = NEW.task_id FOR SHARE;
    IF material IS NULL OR task_scope IS NULL OR
       ROW(material.product_code, material.finishing_code, material.version) IS DISTINCT FROM
       ROW(task_scope.product_code, task_scope.finishing_code, task_scope.version) THEN
        RAISE EXCEPTION 'Operation stock and task versions differ' USING ERRCODE = '23514';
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
    SELECT department_code, process_set_id, product_code, finishing_code, version INTO task_scope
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
    SELECT product_code, finishing_code, version INTO material FROM stock WHERE id = NEW.output_stock_id;
    IF material IS NULL OR
       ROW(material.product_code, material.finishing_code, material.version) IS DISTINCT FROM
       ROW(task_scope.product_code, task_scope.finishing_code, task_scope.version) THEN
        RAISE EXCEPTION 'Assignment output version differs from task' USING ERRCODE = '23514';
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
          AND u.role = 'production' AND u.department_code = 'qc'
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

-- Protect handoff sender, receiver, target version and per-request-line references.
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
    SELECT s.product_code, s.finishing_code, s.version, m.item_kind INTO source_material
    FROM stock s JOIN product_material m ON m.product_code = s.product_code
        AND m.finishing_code = s.finishing_code AND m.item_code = s.item_code WHERE s.id = NEW.stock_id;
    SELECT s.product_code, s.finishing_code, s.version, m.item_kind INTO target_material
    FROM stock s JOIN product_material m ON m.product_code = s.product_code
        AND m.finishing_code = s.finishing_code AND m.item_code = s.item_code WHERE s.id = NEW.target_stock_id;
    IF source_material IS NULL OR target_material IS NULL OR
       ROW(source_material.product_code, source_material.finishing_code, source_material.version) IS DISTINCT FROM
       ROW(target_material.product_code, target_material.finishing_code, target_material.version) THEN
        RAISE EXCEPTION 'Handoff source and target material versions differ' USING ERRCODE = '23514';
    END IF;
    IF NEW.target_stock_id <> NEW.stock_id AND (
       head.move_type <> 'warehouse_in' OR NEW.target_warehouse_code IS NULL OR
       source_material.item_kind <> 'assembly' OR target_material.item_kind <> 'finished' OR source_quality <> 'passed'
    ) THEN
        RAISE EXCEPTION 'Only qualified final-assembly warehouse receipt can change to finished identity'
            USING ERRCODE = '23514';
    END IF;
    IF NEW.target_task_id IS NOT NULL THEN
        SELECT product_code, finishing_code, version, department_code INTO task_scope
        FROM operation_task WHERE id = NEW.target_task_id FOR SHARE;
        SELECT product_code, finishing_code, version INTO material FROM stock WHERE id = NEW.stock_id;
        IF task_scope IS NULL OR material IS NULL OR
           ROW(task_scope.product_code, task_scope.finishing_code, task_scope.version) IS DISTINCT FROM
           ROW(material.product_code, material.finishing_code, material.version) THEN
            RAISE EXCEPTION 'Handoff target task has a different version' USING ERRCODE = '23514';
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
    SELECT s.product_code, s.finishing_code, s.version, m.item_kind, w.quality_status INTO material
    FROM stock_in_warehouse w JOIN stock s ON s.id = w.stock_id
    JOIN product_material m ON m.product_code = s.product_code AND m.finishing_code = s.finishing_code AND m.item_code = s.item_code
    WHERE w.id = NEW.stock_in_warehouse_id;
    IF material IS NULL OR material.item_kind <> 'finished' OR material.quality_status <> 'passed' OR
       ROW(material.product_code, material.finishing_code, material.version) IS DISTINCT FROM
       ROW(NEW.product_code, NEW.finishing_code, NEW.version) THEN
        RAISE EXCEPTION 'Sales line must reference qualified finished stock of its selected version' USING ERRCODE = '23514';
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
BEFORE INSERT OR UPDATE OF plan_type, plan_id, product_code, finishing_code, version, preparation_qc_node_code ON operation_task
FOR EACH ROW EXECUTE FUNCTION check_task_plan_reference();

CREATE TRIGGER production_plan_source
BEFORE INSERT OR UPDATE OF source_plan_no, status ON production_plan
FOR EACH ROW EXECUTE FUNCTION check_production_plan_source();

CREATE TRIGGER production_item_source
BEFORE INSERT OR UPDATE OF plan_no, source_plan_item_id, order_item_id, product_code, finishing_code, version ON production_plan_item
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

-- 事实与维度不可改保护；完整成功操作头最后插入，作为封账点。

-- Lock the configuration parent before protecting all members of a used set version.
CREATE FUNCTION protect_process_set_members() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    set_key BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN set_key := OLD.process_set_id;
    ELSE set_key := NEW.process_set_id; END IF;
    IF TG_OP = 'UPDATE' AND NEW.process_set_id <> OLD.process_set_id THEN
        RAISE EXCEPTION 'A member cannot move to another set version' USING ERRCODE = '23514';
    END IF;
    PERFORM 1 FROM process_set WHERE id = set_key FOR UPDATE;
    IF EXISTS (SELECT 1 FROM public.assignment WHERE process_set_id = set_key) THEN
        RAISE EXCEPTION 'Used set members and prices are immutable; create a new version' USING ERRCODE = '55000';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    -- 校验当前步骤的前后关系，兼容任意插入顺序。修改时跳过原行。
    IF EXISTS (
        SELECT 1 FROM process_set_member m
        WHERE m.process_set_id = set_key
          AND (TG_OP = 'INSERT' OR m.process_code <> OLD.process_code)
          AND ((m.step_no < NEW.step_no AND m.inspection_after IS NULL)
            OR (m.step_no > NEW.step_no AND NEW.inspection_after IS NULL))
    ) THEN
        RAISE EXCEPTION 'Intermediate processes require inspection' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect a used process set identity, keeping revision changes in new rows.
CREATE FUNCTION protect_process_set_version() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW IS NOT DISTINCT FROM OLD THEN RETURN NEW; END IF;
    IF EXISTS (SELECT 1 FROM public.assignment WHERE process_set_id = OLD.id) THEN
        RAISE EXCEPTION 'Used process set versions are immutable' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE FUNCTION assert_reversal_open(p_original TEXT, p_reversal TEXT) RETURNS VOID
LANGUAGE plpgsql AS $function$
DECLARE
    operation_no TEXT;
BEGIN
    SELECT reversal_ledger_no INTO operation_no FROM operation_reversal
    WHERE original_ledger_no = p_original;
    IF operation_no IS NULL OR (p_reversal IS NOT NULL AND operation_no <> p_reversal) THEN
        RAISE EXCEPTION 'Missing matching reversal for %', p_original USING ERRCODE = '23514';
    END IF;
    PERFORM assert_operation_open(operation_no);
END;
$function$;

-- Protect append-only business facts and immutable progress content.
CREATE FUNCTION reject_fact_change() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    original_no TEXT;
    reversal_no TEXT;
BEGIN
    IF TG_OP = 'UPDATE' AND to_jsonb(NEW)->>'reversed_by' IS NOT NULL
       AND to_jsonb(OLD)->>'reversed_by' IS NULL
       -- Generated columns are not populated yet in BEFORE UPDATE.
       AND to_jsonb(NEW) - 'reversed_by' - 'qc_department_code'
           = to_jsonb(OLD) - 'reversed_by' - 'qc_department_code' THEN
        reversal_no := to_jsonb(NEW)->>'reversed_by';
        IF TG_TABLE_NAME = 'material_move_line' THEN
            SELECT created_ledger_no INTO original_no FROM public.material_move WHERE no = OLD.move_no;
        ELSE
            original_no := to_jsonb(OLD)->>'created_ledger_no';
        END IF;
        PERFORM assert_reversal_open(original_no, reversal_no);
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Committed fact rows in % cannot be overwritten or deleted', TG_TABLE_NAME USING ERRCODE = '55000';
END;
$function$;

-- Keep historical balance dimensions fixed while allowing numeric projection changes.
CREATE FUNCTION protect_quantity_dimensions() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF (to_jsonb(NEW) - TG_ARGV) IS DISTINCT FROM (to_jsonb(OLD) - TG_ARGV) THEN
        RAISE EXCEPTION 'Balance identity in % is immutable; debit the old row and credit a new row', TG_TABLE_NAME
            USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- Freeze progress child collections before they can change historical meaning.
CREATE FUNCTION protect_progress_extension() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    PERFORM 1 FROM stock_progress WHERE id = NEW.progress_id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM stock_in_operation WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM stock_in_warehouse WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.processing_record WHERE prior_progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.material_move_line WHERE target_progress_id = NEW.progress_id) THEN
        RAISE EXCEPTION 'Referenced progress cannot acquire extra completed operations or processes' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- Serialize the immutable operation boundary; the completed header is inserted last.
CREATE FUNCTION assert_operation_open(p_operation_no TEXT) RETURNS VOID
LANGUAGE plpgsql AS $function$
BEGIN
    IF p_operation_no IS NULL OR btrim(p_operation_no) = '' THEN
        RAISE EXCEPTION 'Missing operation number' USING ERRCODE = '23502';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('zzmes:operation-seal:' || p_operation_no, 0));
    IF EXISTS (SELECT 1 FROM operation_ledger WHERE no = p_operation_no) THEN
        RAISE EXCEPTION 'Operation % is already sealed', p_operation_no USING ERRCODE = '55000';
    END IF;
END;
$function$;

-- Reject late facts without legacy compatibility or extra posting-state columns.
CREATE FUNCTION require_open_operation() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    operation_no TEXT;
BEGIN
    IF to_jsonb(NEW)->>'reversed_by' IS NOT NULL THEN
        RAISE EXCEPTION 'New facts cannot start reversed' USING ERRCODE = '23514';
    END IF;
    IF TG_TABLE_NAME IN ('material_move', 'inspection') THEN
        IF (NEW.sent_by, NEW.sent_at, NEW.sent_ledger_no) IS DISTINCT FROM
           (NEW.created_by, NEW.created_at, NEW.created_ledger_no) THEN
            RAISE EXCEPTION 'Document must be issued at creation' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF TG_TABLE_NAME = 'operation_reversal' THEN
        IF EXISTS (SELECT 1 FROM operation_reversal WHERE reversal_ledger_no = NEW.original_ledger_no) THEN
            RAISE EXCEPTION 'Cannot reverse a reversal' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF TG_NARGS = 1 THEN
        operation_no := to_jsonb(NEW)->>TG_ARGV[0];
    ELSE
        EXECUTE format('SELECT created_ledger_no FROM %I WHERE no = $1', TG_ARGV[0])
            INTO operation_no USING to_jsonb(NEW)->>TG_ARGV[1];
    END IF;
    IF operation_no IS NULL THEN
        RAISE EXCEPTION 'Missing operation parent for %', TG_TABLE_NAME USING ERRCODE = '23503';
    END IF;
    PERFORM assert_operation_open(operation_no);
    RETURN NEW;
END;
$function$;

-- The original document owns its confirmation.
CREATE FUNCTION protect_document_confirmation() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    fields TEXT[] := ARRAY['received_by', 'received_at', 'received_ledger_no', 'received_quantity', 'qc_department_code'];
BEGIN
    IF TG_OP = 'DELETE' OR OLD.reversed_by IS NOT NULL THEN
        RAISE EXCEPTION 'Document history is immutable' USING ERRCODE = '55000';
    END IF;
    IF NEW.reversed_by IS NOT NULL AND OLD.received_at IS NULL AND NEW.received_at IS NULL
       AND to_jsonb(NEW) - 'reversed_by' - 'qc_department_code' = to_jsonb(OLD) - 'reversed_by' - 'qc_department_code' THEN
        PERFORM assert_reversal_open(OLD.created_ledger_no, NEW.reversed_by);
    ELSIF (to_jsonb(NEW) - fields) IS DISTINCT FROM (to_jsonb(OLD) - fields) THEN
        RAISE EXCEPTION 'Document identity is immutable' USING ERRCODE = '55000';
    ELSIF OLD.received_at IS NULL AND NEW.received_at IS NOT NULL THEN
        PERFORM assert_operation_open(NEW.received_ledger_no);
    ELSIF OLD.received_at IS NOT NULL AND NEW.received_at IS NULL THEN
        PERFORM assert_reversal_open(OLD.received_ledger_no, NULL);
    ELSE
        RAISE EXCEPTION 'Invalid confirmation change' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- One confirmation posts both milestones. A separate historical dispatch stays immutable.
CREATE FUNCTION protect_shipment_milestones() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    fields TEXT[] := ARRAY['confirmed_by', 'confirmed_at', 'confirmed_ledger_no',
                           'dispatched_by', 'dispatched_at', 'dispatched_ledger_no'];
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Shipment facts cannot be deleted' USING ERRCODE = '55000';
    END IF;
    IF OLD.reversed_by IS NOT NULL THEN
        RAISE EXCEPTION 'Reversed document cannot be updated' USING ERRCODE = '55000';
    END IF;
    IF NEW.reversed_by IS NOT NULL AND OLD.confirmed_ledger_no IS NULL AND OLD.dispatched_ledger_no IS NULL
       AND to_jsonb(NEW) - 'reversed_by' = to_jsonb(OLD) - 'reversed_by' THEN
        PERFORM assert_reversal_open(OLD.created_ledger_no, NEW.reversed_by);
        RETURN NEW;
    END IF;
    IF OLD.confirmed_ledger_no IS NOT NULL
       AND (OLD.dispatched_ledger_no IS NULL OR OLD.dispatched_ledger_no = OLD.confirmed_ledger_no)
       AND ROW(NEW.confirmed_by, NEW.confirmed_at, NEW.confirmed_ledger_no,
               NEW.dispatched_by, NEW.dispatched_at, NEW.dispatched_ledger_no) IS NULL
       AND to_jsonb(NEW) - fields = to_jsonb(OLD) - fields THEN
        PERFORM assert_reversal_open(OLD.confirmed_ledger_no, NULL);
        RETURN NEW;
    END IF;
    IF (to_jsonb(NEW) - fields) IS DISTINCT FROM (to_jsonb(OLD) - fields) OR
       (OLD.confirmed_ledger_no IS NOT NULL AND
        ROW(NEW.confirmed_by, NEW.confirmed_at, NEW.confirmed_ledger_no) IS DISTINCT FROM
        ROW(OLD.confirmed_by, OLD.confirmed_at, OLD.confirmed_ledger_no)) OR
       (OLD.dispatched_ledger_no IS NOT NULL AND
        ROW(NEW.dispatched_by, NEW.dispatched_at, NEW.dispatched_ledger_no) IS DISTINCT FROM
        ROW(OLD.dispatched_by, OLD.dispatched_at, OLD.dispatched_ledger_no)) THEN
        RAISE EXCEPTION 'Shipment identity and existing milestones are immutable' USING ERRCODE = '55000';
    END IF;
    IF NEW.confirmed_ledger_no IS DISTINCT FROM OLD.confirmed_ledger_no THEN
        PERFORM assert_operation_open(NEW.confirmed_ledger_no);
    END IF;
    IF NEW.dispatched_ledger_no IS DISTINCT FROM OLD.dispatched_ledger_no THEN
        PERFORM assert_operation_open(NEW.dispatched_ledger_no);
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect physical source/debit/output directions with bounded primary-key reads.
CREATE FUNCTION check_consumption_references() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
    consumer operation_ledger_line%ROWTYPE;
    output operation_ledger_line%ROWTYPE;
BEGIN
    SELECT * INTO source FROM operation_ledger_line WHERE id = NEW.source_ledger_line_id;
    SELECT * INTO consumer FROM operation_ledger_line WHERE id = NEW.consumer_ledger_line_id;
    IF source.quantity_delta IS NULL OR consumer.quantity_delta IS NULL OR
       source.quantity_delta <= 0 OR consumer.quantity_delta >= 0 OR
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id, source.stock_in_document_id) IS DISTINCT FROM
       ROW(consumer.stock_in_operation_id, consumer.stock_in_warehouse_id, consumer.stock_in_document_id) OR
       (source.ledger_no = consumer.ledger_no AND source.line_no >= consumer.line_no) THEN
        RAISE EXCEPTION 'Consumption must connect a real earlier receipt and same-position debit' USING ERRCODE = '23514';
    END IF;
    IF source.ledger_no <> consumer.ledger_no AND
       NOT EXISTS (SELECT 1 FROM operation_ledger WHERE no = source.ledger_no) THEN
        RAISE EXCEPTION 'A prior source operation must already be sealed' USING ERRCODE = '23514';
    END IF;
    PERFORM assert_operation_open(consumer.ledger_no);
    IF NEW.output_ledger_line_id IS NOT NULL THEN
        SELECT * INTO output FROM operation_ledger_line WHERE id = NEW.output_ledger_line_id;
        IF output.quantity_delta IS NULL OR output.quantity_delta <= 0 OR
           output.ledger_no <> consumer.ledger_no OR output.line_no <= consumer.line_no THEN
            RAISE EXCEPTION 'Output must be a later physical credit of the consuming operation' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

-- Keep actual task, plan, node and material identity stable during scheduling.
CREATE FUNCTION protect_task_identity() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF OLD.process_set_id IS DISTINCT FROM NEW.process_set_id AND
       EXISTS (SELECT 1 FROM assignment WHERE task_id = OLD.id AND reversed_by IS NULL) THEN
        RAISE EXCEPTION 'The process set is locked after first dispatch' USING ERRCODE = '55000';
    END IF;
    IF (to_jsonb(NEW) - ARRAY['due_date', 'process_set_id']) IS DISTINCT FROM
       (to_jsonb(OLD) - ARRAY['due_date', 'process_set_id']) THEN
        RAISE EXCEPTION 'A task identity cannot be rewritten after creation' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER process_set_members_immutable
BEFORE INSERT OR UPDATE OR DELETE ON process_set_member
FOR EACH ROW EXECUTE FUNCTION protect_process_set_members();

CREATE TRIGGER process_set_version_immutable
BEFORE UPDATE ON process_set
FOR EACH ROW EXECUTE FUNCTION protect_process_set_version();

CREATE TRIGGER immutable_assignment
BEFORE UPDATE OR DELETE ON assignment
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_assignment_item
BEFORE UPDATE OR DELETE ON assignment_item
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_repair
BEFORE UPDATE OR DELETE ON repair
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_repair_source
BEFORE UPDATE OR DELETE ON repair_source
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_repair_item
BEFORE UPDATE OR DELETE ON repair_item
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_processing_record
BEFORE UPDATE OR DELETE ON processing_record
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER inspection_confirmation
BEFORE UPDATE OR DELETE ON inspection
FOR EACH ROW EXECUTE FUNCTION protect_document_confirmation();

CREATE TRIGGER immutable_quality_assignment
BEFORE UPDATE OR DELETE ON quality_assignment
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_inspection_result
BEFORE UPDATE OR DELETE ON inspection_result
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_inspection_result_output
BEFORE UPDATE OR DELETE ON inspection_result_output
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_material_request
BEFORE UPDATE OR DELETE ON material_request
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_material_request_item
BEFORE UPDATE OR DELETE ON material_request_item
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_material_move_line
BEFORE UPDATE OR DELETE ON material_move_line
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_sales_shipment_item
BEFORE UPDATE OR DELETE ON sales_shipment_item
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_sales_shipment_line
BEFORE UPDATE OR DELETE ON sales_shipment_line
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_operation_ledger
BEFORE UPDATE OR DELETE ON operation_ledger
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_operation_ledger_line
BEFORE UPDATE OR DELETE ON operation_ledger_line
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_material_stock_consumption
BEFORE UPDATE OR DELETE ON material_stock_consumption
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_stock_progress
BEFORE UPDATE OR DELETE ON stock_progress
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_stock_progress_operation
BEFORE UPDATE OR DELETE ON stock_progress_operation
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER immutable_stock_progress_process
BEFORE UPDATE OR DELETE ON stock_progress_process
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER dimensions_stock
BEFORE UPDATE ON stock
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');

CREATE TRIGGER dimensions_stock_in_operation
BEFORE UPDATE ON stock_in_operation
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');

CREATE TRIGGER dimensions_stock_in_warehouse
BEFORE UPDATE ON stock_in_warehouse
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');

CREATE TRIGGER dimensions_stock_source_balance
BEFORE UPDATE ON stock_source_balance
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('remaining_quantity');

CREATE TRIGGER progress_operation_extension
BEFORE INSERT ON stock_progress_operation
FOR EACH ROW EXECUTE FUNCTION protect_progress_extension();

CREATE TRIGGER progress_process_extension
BEFORE INSERT ON stock_progress_process
FOR EACH ROW EXECUTE FUNCTION protect_progress_extension();

CREATE TRIGGER open_operation_header
BEFORE INSERT ON operation_ledger
FOR EACH ROW EXECUTE FUNCTION require_open_operation('no');

CREATE TRIGGER open_operation_line
BEFORE INSERT ON operation_ledger_line
FOR EACH ROW EXECUTE FUNCTION require_open_operation('ledger_no');

CREATE TRIGGER open_operation_assignment
BEFORE INSERT ON assignment
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_repair
BEFORE INSERT ON repair
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_processing_record
BEFORE INSERT ON processing_record
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_inspection
BEFORE INSERT ON inspection
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_quality_assignment
BEFORE INSERT ON quality_assignment
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_inspection_result
BEFORE INSERT ON inspection_result
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_material_request
BEFORE INSERT ON material_request
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_material_move
BEFORE INSERT ON material_move
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_sales_shipment
BEFORE INSERT ON sales_shipment
FOR EACH ROW EXECUTE FUNCTION require_open_operation('created_ledger_no');

CREATE TRIGGER open_operation_assignment_item
BEFORE INSERT ON assignment_item
FOR EACH ROW EXECUTE FUNCTION require_open_operation('assignment', 'assignment_no');

CREATE TRIGGER open_operation_repair_source
BEFORE INSERT ON repair_source
FOR EACH ROW EXECUTE FUNCTION require_open_operation('repair', 'repair_no');

CREATE TRIGGER open_operation_repair_item
BEFORE INSERT ON repair_item
FOR EACH ROW EXECUTE FUNCTION require_open_operation('repair', 'repair_no');

CREATE TRIGGER open_operation_inspection_result_output
BEFORE INSERT ON inspection_result_output
FOR EACH ROW EXECUTE FUNCTION require_open_operation('inspection_result', 'inspection_result_no');

CREATE TRIGGER open_operation_material_request_item
BEFORE INSERT ON material_request_item
FOR EACH ROW EXECUTE FUNCTION require_open_operation('material_request', 'request_no');

CREATE TRIGGER open_operation_material_move_line
BEFORE INSERT ON material_move_line
FOR EACH ROW EXECUTE FUNCTION require_open_operation('material_move', 'move_no');

CREATE TRIGGER open_operation_sales_shipment_item
BEFORE INSERT ON sales_shipment_item
FOR EACH ROW EXECUTE FUNCTION require_open_operation('sales_shipment', 'shipment_no');

CREATE TRIGGER open_operation_sales_shipment_line
BEFORE INSERT ON sales_shipment_line
FOR EACH ROW EXECUTE FUNCTION require_open_operation('sales_shipment', 'shipment_no');

CREATE TRIGGER document_confirmation
BEFORE UPDATE OR DELETE ON material_move
FOR EACH ROW EXECUTE FUNCTION protect_document_confirmation();

CREATE TRIGGER shipment_milestones
BEFORE UPDATE OR DELETE ON sales_shipment
FOR EACH ROW EXECUTE FUNCTION protect_shipment_milestones();

CREATE TRIGGER consumption_references
BEFORE INSERT ON material_stock_consumption
FOR EACH ROW EXECUTE FUNCTION check_consumption_references();

CREATE TRIGGER task_identity
BEFORE UPDATE ON operation_task
FOR EACH ROW EXECUTE FUNCTION protect_task_identity();

CREATE TRIGGER source_projection_history
BEFORE DELETE ON stock_source_balance
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

-- Keep an actual route ID permanently tied to the same product version.
CREATE FUNCTION protect_route_identity() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF (NEW.id, NEW.product_code, NEW.finishing_code, NEW.version)
       IS DISTINCT FROM (OLD.id, OLD.product_code, OLD.finishing_code, OLD.version) THEN
        RAISE EXCEPTION 'A route cannot be reassigned to another product version' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect historical and pending warehouse-custody references.
CREATE FUNCTION protect_warehouse_custody() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.department_code = OLD.department_code THEN RETURN NEW; END IF;
    IF EXISTS (SELECT 1 FROM stock_in_warehouse WHERE warehouse_code = OLD.code) OR
       EXISTS (SELECT 1 FROM public.material_move_line WHERE target_warehouse_code = OLD.code) THEN
        RAISE EXCEPTION 'Referenced warehouse custody cannot rewrite material history' USING ERRCODE = '23503';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER route_identity
BEFORE UPDATE ON product_route
FOR EACH ROW EXECUTE FUNCTION protect_route_identity();

CREATE TRIGGER warehouse_custody
BEFORE UPDATE OF department_code ON warehouse_bin
FOR EACH ROW EXECUTE FUNCTION protect_warehouse_custody();

CREATE TRIGGER immutable_inspection_source
BEFORE UPDATE OR DELETE ON inspection_source
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER open_operation_inspection_source
BEFORE INSERT ON inspection_source
FOR EACH ROW EXECUTE FUNCTION require_open_operation('inspection', 'inspection_no');

CREATE TRIGGER immutable_operation_reversal
BEFORE UPDATE OR DELETE ON operation_reversal
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER open_operation_reversal
BEFORE INSERT ON operation_reversal
FOR EACH ROW EXECUTE FUNCTION require_open_operation('reversal_ledger_no');

CREATE TRIGGER dimensions_document_stock
BEFORE UPDATE ON stock_in_document
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');

-- Require matching physical sources, consumption edges and document credits.
CREATE FUNCTION check_document_item_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    posting TEXT;
    creation TEXT;
BEGIN
    -- Only historical documents without an original posting may be backfilled once.
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND (
        OLD.credit_line_id IS NOT NULL OR
        (to_jsonb(OLD) - ARRAY['credit_line_id','stock_in_document_id']) IS DISTINCT FROM
        (to_jsonb(NEW) - ARRAY['credit_line_id','stock_in_document_id'])
    )) THEN
        RAISE EXCEPTION 'Document stock items are immutable' USING ERRCODE = '55000';
    END IF;
    SELECT credit.ledger_no, d.created_ledger_no INTO posting, creation
    FROM operation_ledger_line credit
    JOIN stock_in_document d ON d.id = credit.stock_in_document_id
    JOIN material_stock_consumption edge ON edge.output_ledger_line_id = credit.id
    JOIN operation_ledger_line source ON source.id = edge.source_ledger_line_id
    LEFT JOIN material_move_line ml ON ml.id = NEW.move_line_id
    LEFT JOIN material_move m ON m.no = ml.move_no
    LEFT JOIN inspection i ON i.no = NEW.inspection_no
    LEFT JOIN stock_in_operation b ON b.id = source.stock_in_operation_id
    WHERE credit.id = NEW.credit_line_id AND edge.source_ledger_line_id = NEW.source_ledger_line_id
      AND edge.quantity = NEW.quantity AND credit.quantity_delta = NEW.quantity
      AND d.id = NEW.stock_in_document_id AND d.stock_id = COALESCE(ml.stock_id, i.stock_id)
      AND d.created_ledger_no = COALESCE(m.created_ledger_no, i.created_ledger_no)
      AND ((ml.id IS NOT NULL AND source.stock_in_operation_id IS NOT DISTINCT FROM ml.source_stock_in_operation_id
            AND source.stock_in_warehouse_id IS NOT DISTINCT FROM ml.source_stock_in_warehouse_id)
           OR (i.no IS NOT NULL AND i.created_ledger_no = source.ledger_no AND b.task_id = i.task_id
               AND b.stock_id = i.stock_id AND b.work_status = 'pending_inspection'
               AND source.quantity_delta = NEW.quantity));
    IF posting IS NULL OR (TG_OP = 'INSERT' AND posting <> creation) THEN
        RAISE EXCEPTION 'Invalid document stock credit' USING ERRCODE = '23514';
    END IF;
    PERFORM assert_operation_open(posting);
    RETURN NEW;
END;
$function$;

CREATE TRIGGER document_item_reference
BEFORE INSERT OR UPDATE OR DELETE ON stock_in_document_item
FOR EACH ROW EXECUTE FUNCTION check_document_item_reference();
