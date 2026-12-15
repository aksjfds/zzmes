-- 单职责引用检查；不解析流程图，不累计库存，不选择业务节点。

-- Validate a local step reference against the task's actual route.
CREATE FUNCTION assert_task_step(p_task_id BIGINT, p_step_no INTEGER, p_process_code TEXT DEFAULT NULL, p_require_step BOOLEAN DEFAULT FALSE) RETURNS VOID
LANGUAGE plpgsql AS $function$
DECLARE
    route_key BIGINT;
    actual_process TEXT;
BEGIN
    SELECT processing_route_id INTO route_key FROM operation_task WHERE id = p_task_id FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Missing task %', p_task_id USING ERRCODE = '23503';
    END IF;
    IF p_step_no IS NULL THEN
        IF p_require_step AND route_key IS NOT NULL THEN
            RAISE EXCEPTION 'A selected route requires an actual step' USING ERRCODE = '23514';
        END IF;
        RETURN;
    END IF;
    SELECT process_code INTO actual_process FROM processing_route_step
    WHERE processing_route_id = route_key AND step_no = p_step_no;
    IF NOT FOUND OR (p_process_code IS NOT NULL AND actual_process <> p_process_code) THEN
        RAISE EXCEPTION 'Task step and process do not match the selected route' USING ERRCODE = '23514';
    END IF;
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
DECLARE
    actual_department TEXT;
BEGIN
    CASE NEW.scope_kind
        WHEN 'department' THEN
            SELECT code INTO actual_department FROM department WHERE code = NEW.scope_code FOR SHARE;
        WHEN 'group' THEN
            SELECT department_code INTO actual_department FROM "group" WHERE code = NEW.scope_code FOR SHARE;
        WHEN 'workshop' THEN
            SELECT department_code INTO actual_department FROM workshop WHERE code = NEW.scope_code FOR SHARE;
        ELSE
            RAISE EXCEPTION 'Unknown processing-route scope' USING ERRCODE = '23514';
    END CASE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Missing processing-route scope' USING ERRCODE = '23503';
    END IF;
    IF actual_department <> NEW.department_code THEN
        RAISE EXCEPTION 'Processing-route department differs from scope' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Reverse protection of processing-route department/group/workshop references.
CREATE FUNCTION protect_processing_scope_parent() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.code = OLD.code AND
       (to_jsonb(NEW)->>'department_code') IS NOT DISTINCT FROM (to_jsonb(OLD)->>'department_code') THEN
        RETURN NEW;
    END IF;
    IF EXISTS (SELECT 1 FROM processing_route WHERE scope_kind = TG_ARGV[0] AND scope_code = OLD.code) THEN
        RAISE EXCEPTION 'A processing route references this organization scope' USING ERRCODE = '23503';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$function$;

-- Keep QC worker pay and account binding valid when workers change.
CREATE FUNCTION check_worker_inspection_pay() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    actual_department TEXT;
BEGIN
    SELECT department_code INTO actual_department FROM workshop WHERE code = NEW.workshop_code FOR SHARE;
    IF actual_department = 'qc' AND NEW.pay_type <> 'piece' THEN
        RAISE EXCEPTION 'Inspection workers must be piece-rate workers' USING ERRCODE = '23514';
    END IF;
    IF actual_department IS DISTINCT FROM 'qc' AND
       EXISTS (SELECT 1 FROM users WHERE worker_code = NEW.code) THEN
        RAISE EXCEPTION 'An inspection account references this worker' USING ERRCODE = '23503';
    END IF;
    RETURN NEW;
END;
$function$;

-- Validate the real QC-account-to-worker relation.
CREATE FUNCTION check_account_worker_binding() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    actual_department TEXT;
    actual_pay TEXT;
BEGIN
    IF NEW.worker_code IS NULL THEN RETURN NEW; END IF;
    SELECT w.department_code, worker.pay_type INTO actual_department, actual_pay
    FROM worker JOIN workshop w ON w.code = worker.workshop_code
    WHERE worker.code = NEW.worker_code FOR SHARE OF worker, w;
    IF actual_department IS DISTINCT FROM NEW.department_code OR
       actual_department IS DISTINCT FROM 'qc' OR actual_pay IS DISTINCT FROM 'piece' THEN
        RAISE EXCEPTION 'Inspection account and actual worker scope differ' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Reverse account/pay protection when a workshop department changes.
CREATE FUNCTION protect_workshop_inspection_binding() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.department_code = OLD.department_code THEN RETURN NEW; END IF;
    IF NEW.department_code = 'qc' AND
       EXISTS (SELECT 1 FROM worker WHERE workshop_code = OLD.code AND pay_type <> 'piece') THEN
        RAISE EXCEPTION 'A QC workshop cannot contain time-rate workers' USING ERRCODE = '23514';
    END IF;
    IF NEW.department_code <> 'qc' AND EXISTS (
        SELECT 1 FROM worker JOIN users ON users.worker_code = worker.code WHERE worker.workshop_code = OLD.code
    ) THEN
        RAISE EXCEPTION 'Inspection accounts reference this workshop' USING ERRCODE = '23503';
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
    PERFORM assert_task_step(NEW.task_id, NEW.current_step_no);
    IF NEW.processing_worker_code IS NOT NULL THEN
        SELECT shop.department_code INTO worker_department FROM worker
        JOIN workshop shop ON shop.code = worker.workshop_code WHERE worker.code = NEW.processing_worker_code;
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

-- Protect assignment task/route/step/process/worker/output references.
CREATE FUNCTION check_assignment_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    worker_shop TEXT;
    process_shop TEXT;
    material RECORD;
    task_scope RECORD;
BEGIN
    SELECT processing_route_id, product_code, version, edition INTO task_scope
    FROM operation_task WHERE id = NEW.task_id FOR SHARE;
    IF task_scope IS NULL OR NEW.processing_route_id IS DISTINCT FROM task_scope.processing_route_id THEN
        RAISE EXCEPTION 'Assignment differs from the selected task route' USING ERRCODE = '23514';
    END IF;
    PERFORM assert_task_step(NEW.task_id, NEW.step_no, NEW.process_code, TRUE);
    SELECT workshop_code INTO worker_shop FROM worker WHERE code = NEW.worker_code FOR SHARE;
    SELECT workshop_code INTO process_shop FROM process WHERE code = NEW.process_code FOR SHARE;
    IF worker_shop IS NULL OR worker_shop IS DISTINCT FROM process_shop THEN
        RAISE EXCEPTION 'Assignment worker and process workshops differ' USING ERRCODE = '23514';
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

-- Protect repair root assignment and unchanged process scope.
CREATE FUNCTION check_repair_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    original_process TEXT;
    result_assignment TEXT;
    actual_shop TEXT;
    expected_shop TEXT;
BEGIN
    SELECT p.assignment_no INTO result_assignment FROM inspection_result r
    JOIN processing_record p ON p.no = r.processing_record_no WHERE r.no = NEW.source_inspection_result_no;
    IF result_assignment IS DISTINCT FROM NEW.assignment_no THEN
        RAISE EXCEPTION 'Repair result does not belong to the original assignment' USING ERRCODE = '23514';
    END IF;
    SELECT process_code INTO original_process FROM assignment WHERE no = NEW.assignment_no;
    SELECT workshop_code INTO expected_shop FROM process WHERE code = original_process FOR SHARE;
    SELECT workshop_code INTO actual_shop FROM worker WHERE code = NEW.worker_code FOR SHARE;
    IF actual_shop IS NULL OR actual_shop IS DISTINCT FROM expected_shop THEN
        RAISE EXCEPTION 'Repair worker cannot perform the original process' USING ERRCODE = '23514';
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
    IF NEW.prior_progress_id IS NOT NULL THEN
        SELECT output_stock_id INTO expected_stock FROM assignment WHERE no = NEW.assignment_no;
        SELECT stock_id INTO actual_stock FROM stock_progress WHERE id = NEW.prior_progress_id;
        IF actual_stock IS NULL OR actual_stock IS DISTINCT FROM expected_stock THEN
            RAISE EXCEPTION 'Prior progress belongs to a different target material' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NEW;
END;
$function$;

-- Validate a completed process against its actual task and optional route.
CREATE FUNCTION check_progress_process_step() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    PERFORM assert_task_step(NEW.task_id, NEW.step_no, NEW.process_code, TRUE);
    RETURN NEW;
END;
$function$;

-- Validate internal or independent QC references, including manual stocking QC.
CREATE FUNCTION check_inspection_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    origin_task BIGINT;
    actual_node TEXT;
    actual_workshop TEXT;
BEGIN
    PERFORM 1 FROM processing_record WHERE no = NEW.processing_record_no FOR UPDATE;
    IF EXISTS (SELECT 1 FROM inspection_result WHERE processing_record_no = NEW.processing_record_no) THEN
        RAISE EXCEPTION 'A completed processing result cannot acquire an inspection' USING ERRCODE = '23514';
    END IF;
    SELECT a.task_id INTO origin_task FROM processing_record p
    JOIN assignment a ON a.no = p.assignment_no WHERE p.no = NEW.processing_record_no;
    IF NEW.qc_step_no IS NOT NULL THEN
        IF NEW.qc_task_id IS DISTINCT FROM origin_task THEN
            RAISE EXCEPTION 'Internal inspection must retain its production task' USING ERRCODE = '23514';
        END IF;
        PERFORM assert_task_step(NEW.qc_task_id, NEW.qc_step_no);
        SELECT proc.workshop_code INTO actual_workshop FROM operation_task t
        JOIN processing_route_step s ON s.processing_route_id = t.processing_route_id AND s.step_no = NEW.qc_step_no
        JOIN process proc ON proc.code = s.process_code WHERE t.id = NEW.qc_task_id AND proc.department_code = 'qc';
        IF actual_workshop IS DISTINCT FROM NEW.inspection_workshop_code THEN
            RAISE EXCEPTION 'Internal QC step and inspection workshop differ' USING ERRCODE = '23514';
        END IF;
    ELSE
        SELECT operation_node_code INTO actual_node FROM operation_task
        WHERE id = NEW.qc_task_id AND department_code = 'qc' FOR SHARE;
        IF actual_node IS DISTINCT FROM NEW.qc_node_code THEN
            RAISE EXCEPTION 'Independent QC task differs from the inspection definition' USING ERRCODE = '23514';
        END IF;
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
    expected_record TEXT;
    expected_worker TEXT;
    actor_worker TEXT;
BEGIN
    PERFORM 1 FROM processing_record WHERE no = NEW.processing_record_no FOR UPDATE;
    IF NEW.quality_assignment_no IS NULL AND
       EXISTS (SELECT 1 FROM inspection WHERE processing_record_no = NEW.processing_record_no) THEN
        RAISE EXCEPTION 'An inspected execution cannot use the non-QC result branch' USING ERRCODE = '23514';
    END IF;
    IF NEW.quality_assignment_no IS NOT NULL THEN
        SELECT i.processing_record_no, q.inspector_worker_code INTO expected_record, expected_worker
        FROM quality_assignment q JOIN inspection i ON i.no = q.inspection_no WHERE q.no = NEW.quality_assignment_no;
        SELECT worker_code INTO actor_worker FROM users WHERE id = NEW.created_by FOR SHARE;
        IF expected_record IS DISTINCT FROM NEW.processing_record_no OR actor_worker IS DISTINCT FROM expected_worker THEN
            RAISE EXCEPTION 'QC result must match this inspection and its assigned worker account' USING ERRCODE = '23514';
        END IF;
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
        SELECT a.task_id, a.output_stock_id INTO expected_task, expected_stock FROM repair r
        JOIN assignment a ON a.no = r.assignment_no WHERE r.no = NEW.repair_no;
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
CREATE FUNCTION check_handoff_line_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    head material_handoff%ROWTYPE;
    source_department TEXT;
    source_quality TEXT;
    source_material RECORD;
    target_material RECORD;
    expected_department TEXT;
    request_row RECORD;
    material RECORD;
    task_scope RECORD;
BEGIN
    SELECT * INTO head FROM material_handoff WHERE no = NEW.handoff_no;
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
       head.handoff_type <> 'warehouse_in' OR NEW.target_warehouse_code IS NULL OR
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
        IF head.handoff_type = 'inspection' THEN expected_department := 'qc';
        ELSE expected_department := task_scope.department_code; END IF;
        PERFORM assert_task_step(NEW.target_task_id, NEW.target_step_no);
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
           request_row.quantity IS DISTINCT FROM NEW.quantity OR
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

-- Validate transit snapshot references, retaining the dispatched source progress.
CREATE FUNCTION check_transit_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    line material_handoff_line%ROWTYPE;
    expected_task BIGINT;
    expected_step INTEGER;
    expected_warehouse TEXT;
    expected_progress BIGINT;
    expected_quality TEXT;
    mode TEXT;
BEGIN
    SELECT * INTO line FROM material_handoff_line WHERE id = NEW.handoff_line_id;
    IF NEW.quantity NOT IN (0, line.quantity) THEN
        RAISE EXCEPTION 'Transit handoff lines must be received in full' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' THEN RETURN NEW; END IF;
    SELECT transfer_mode INTO mode FROM material_handoff WHERE no = line.handoff_no;
    IF mode IS DISTINCT FROM 'transit' OR NEW.stock_id IS DISTINCT FROM line.stock_id OR
       NEW.target_task_id IS DISTINCT FROM line.target_task_id OR
       NEW.target_step_no IS DISTINCT FROM line.target_step_no OR
       NEW.target_warehouse_code IS DISTINCT FROM line.target_warehouse_code THEN
        RAISE EXCEPTION 'Transit row differs from its actual handoff line' USING ERRCODE = '23514';
    END IF;
    IF line.source_stock_in_operation_id IS NOT NULL THEN
        SELECT task_id, current_step_no, progress_id, quality_status
        INTO expected_task, expected_step, expected_progress, expected_quality
        FROM stock_in_operation WHERE id = line.source_stock_in_operation_id;
    ELSE
        SELECT warehouse_code, progress_id, quality_status INTO expected_warehouse, expected_progress, expected_quality
        FROM stock_in_warehouse WHERE id = line.source_stock_in_warehouse_id;
    END IF;
    IF NEW.source_task_id IS DISTINCT FROM expected_task OR NEW.source_step_no IS DISTINCT FROM expected_step OR
       NEW.source_warehouse_code IS DISTINCT FROM expected_warehouse OR
       NEW.progress_id IS DISTINCT FROM expected_progress OR NEW.quality_status IS DISTINCT FROM expected_quality OR
       NEW.quantity > line.quantity THEN
        RAISE EXCEPTION 'Transit source snapshot or quantity differs from the handoff source' USING ERRCODE = '23514';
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
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id, source.stock_in_transit_id) IS DISTINCT FROM
       ROW(NEW.stock_in_operation_id, NEW.stock_in_warehouse_id, NEW.stock_in_transit_id) OR
       NEW.remaining_quantity > source.quantity_delta THEN
        RAISE EXCEPTION 'Source projection must reference its real physical credit' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect reservation-to-credit-to-handoff position references.
CREATE FUNCTION check_reservation_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
    line material_handoff_line%ROWTYPE;
BEGIN
    SELECT * INTO source FROM operation_ledger_line WHERE id = NEW.source_ledger_line_id;
    SELECT * INTO line FROM material_handoff_line WHERE id = NEW.handoff_line_id;
    IF source.quantity_delta IS NULL OR source.quantity_delta <= 0 OR
       source.stock_in_operation_id IS DISTINCT FROM line.source_stock_in_operation_id OR
       source.stock_in_warehouse_id IS DISTINCT FROM line.source_stock_in_warehouse_id OR
       source.stock_in_transit_id IS NOT NULL THEN
        RAISE EXCEPTION 'Reservation does not protect the actual handoff source' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

-- Keep reservation movements separate from stock and at their real position.
CREATE FUNCTION check_ledger_reservation_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
BEGIN
    IF NEW.reservation_id IS NULL THEN RETURN NEW; END IF;
    SELECT l.* INTO source FROM stock_reservation r
    JOIN operation_ledger_line l ON l.id = r.source_ledger_line_id WHERE r.id = NEW.reservation_id;
    IF source.id IS NULL OR
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id, source.stock_in_transit_id) IS DISTINCT FROM
       ROW(NEW.stock_in_operation_id, NEW.stock_in_warehouse_id, NEW.stock_in_transit_id) THEN
        RAISE EXCEPTION 'Reservation movement must use the protected physical position' USING ERRCODE = '23514';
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
    SELECT a.output_stock_id, COALESCE(i.qc_task_id, a.task_id) INTO expected_stock, expected_task
    FROM processing_record p JOIN assignment a ON a.no = p.assignment_no
    LEFT JOIN quality_assignment q ON q.no = result_row.quality_assignment_no
    LEFT JOIN inspection i ON i.no = q.inspection_no WHERE p.no = result_row.processing_record_no;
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

-- Validate inspection and its fully created handoff without choosing a QC node.
CREATE FUNCTION check_inspection_handoff_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    head material_handoff%ROWTYPE;
    output_stock BIGINT;
BEGIN
    SELECT * INTO head FROM material_handoff WHERE no = NEW.handoff_no;
    SELECT a.output_stock_id INTO output_stock FROM processing_record p
    JOIN assignment a ON a.no = p.assignment_no WHERE p.no = NEW.processing_record_no;
    IF head.no IS NULL OR head.handoff_type <> 'inspection' OR head.transfer_mode <> 'direct' OR
       NOT EXISTS (SELECT 1 FROM material_handoff_line WHERE handoff_no = NEW.handoff_no) OR EXISTS (
           SELECT 1 FROM material_handoff_line WHERE handoff_no = NEW.handoff_no AND
           (target_task_id IS DISTINCT FROM NEW.qc_task_id OR target_step_no IS DISTINCT FROM NEW.qc_step_no OR
            stock_id IS DISTINCT FROM output_stock OR target_warehouse_code IS NOT NULL)
       ) THEN
        RAISE EXCEPTION 'Inspection must reference its actual full direct handoff' USING ERRCODE = '23514';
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
        SELECT 1 FROM material_handoff_line
        WHERE inspection_result_no = NEW.inspection_result_no AND result_type = NEW.result_type
          AND handoff_no <> NEW.handoff_no
    ) THEN
        RAISE EXCEPTION 'This complete result category already has another handoff' USING ERRCODE = '23505';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER task_plan_reference
BEFORE INSERT OR UPDATE OF plan_type, plan_id, product_code, version, edition, preparation_qc_node_code ON operation_task
FOR EACH ROW EXECUTE FUNCTION check_task_plan_reference();

CREATE TRIGGER production_item_identity
BEFORE UPDATE OR DELETE ON production_plan_item
FOR EACH ROW EXECUTE FUNCTION protect_plan_item_identity('production');

CREATE TRIGGER stocking_item_identity
BEFORE UPDATE OR DELETE ON stocking_plan_item
FOR EACH ROW EXECUTE FUNCTION protect_plan_item_identity('stocking');

CREATE TRIGGER processing_scope_reference
BEFORE INSERT OR UPDATE OF scope_kind, scope_code, department_code ON processing_route
FOR EACH ROW EXECUTE FUNCTION check_processing_scope();

CREATE TRIGGER scope_parent_department
BEFORE UPDATE OR DELETE ON department
FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('department');

CREATE TRIGGER scope_parent_group
BEFORE UPDATE OR DELETE ON "group"
FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('group');

CREATE TRIGGER scope_parent_workshop
BEFORE UPDATE OR DELETE ON workshop
FOR EACH ROW EXECUTE FUNCTION protect_processing_scope_parent('workshop');

CREATE TRIGGER worker_inspection_pay
BEFORE INSERT OR UPDATE OF workshop_code, pay_type ON worker
FOR EACH ROW EXECUTE FUNCTION check_worker_inspection_pay();

CREATE TRIGGER account_worker_reference
BEFORE INSERT OR UPDATE OF worker_code, department_code, position ON users
FOR EACH ROW EXECUTE FUNCTION check_account_worker_binding();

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

CREATE TRIGGER progress_process_step
BEFORE INSERT ON stock_progress_process
FOR EACH ROW EXECUTE FUNCTION check_progress_process_step();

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

CREATE TRIGGER handoff_line_reference
BEFORE INSERT ON material_handoff_line
FOR EACH ROW EXECUTE FUNCTION check_handoff_line_reference();

CREATE TRIGGER request_item_warehouse
BEFORE INSERT ON material_request_item
FOR EACH ROW EXECUTE FUNCTION check_request_item_warehouse();

CREATE TRIGGER transit_reference
BEFORE INSERT OR UPDATE OF quantity ON stock_in_transit
FOR EACH ROW EXECUTE FUNCTION check_transit_reference();

CREATE TRIGGER sales_stock_reference
BEFORE INSERT ON sales_shipment_line
FOR EACH ROW EXECUTE FUNCTION check_sales_stock_reference();

CREATE TRIGGER source_balance_reference
BEFORE INSERT OR UPDATE OF remaining_quantity ON stock_source_balance
FOR EACH ROW EXECUTE FUNCTION check_source_balance_reference();

CREATE TRIGGER reservation_reference
BEFORE INSERT ON stock_reservation
FOR EACH ROW EXECUTE FUNCTION check_reservation_reference();

CREATE TRIGGER ledger_reservation_reference
BEFORE INSERT ON operation_ledger_line
FOR EACH ROW EXECUTE FUNCTION check_ledger_reservation_reference();

CREATE CONSTRAINT TRIGGER result_output_reference
AFTER INSERT ON inspection_result_output
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_result_output_reference();

CREATE CONSTRAINT TRIGGER inspection_handoff_reference
AFTER INSERT ON inspection
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_inspection_handoff_reference();

CREATE TRIGGER result_transfer_reference
BEFORE INSERT ON material_handoff_line
FOR EACH ROW EXECUTE FUNCTION protect_result_transfer_reference();
