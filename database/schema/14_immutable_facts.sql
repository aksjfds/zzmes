-- 事实与维度不可改保护；完整成功操作头最后插入，作为封账点。

-- Lock the configuration parent before protecting all steps of a used route version.
CREATE FUNCTION protect_processing_route_steps() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    route_key BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN route_key := OLD.processing_route_id;
    ELSE route_key := NEW.processing_route_id; END IF;
    IF TG_OP = 'UPDATE' AND NEW.processing_route_id <> OLD.processing_route_id THEN
        RAISE EXCEPTION 'A step cannot move to another route version' USING ERRCODE = '23514';
    END IF;
    PERFORM 1 FROM processing_route WHERE id = route_key FOR UPDATE;
    IF EXISTS (SELECT 1 FROM assignment WHERE processing_route_id = route_key) THEN
        RAISE EXCEPTION 'Used route steps and prices are immutable; create a new version' USING ERRCODE = '55000';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$function$;

-- Protect a used processing-route identity, keeping revision changes in new rows.
CREATE FUNCTION protect_processing_route_version() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW IS NOT DISTINCT FROM OLD THEN RETURN NEW; END IF;
    IF EXISTS (SELECT 1 FROM assignment WHERE processing_route_id = OLD.id) THEN
        RAISE EXCEPTION 'Used processing-route versions are immutable' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- Protect append-only business facts and immutable progress content.
CREATE FUNCTION reject_fact_change() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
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
       EXISTS (SELECT 1 FROM stock_in_transit WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM processing_record WHERE prior_progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM material_handoff_line WHERE target_progress_id = NEW.progress_id) THEN
        RAISE EXCEPTION 'Referenced progress cannot acquire extra completed operations or processes' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- Preserve reservation identity and record release only once.
CREATE FUNCTION protect_reservation_release() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Reservation facts cannot be deleted' USING ERRCODE = '55000';
    END IF;
    IF (to_jsonb(NEW) - 'released_at') IS DISTINCT FROM (to_jsonb(OLD) - 'released_at') OR
       (OLD.released_at IS NOT NULL AND NEW.released_at IS DISTINCT FROM OLD.released_at) THEN
        RAISE EXCEPTION 'Only the first reservation release can be recorded' USING ERRCODE = '55000';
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
    PERFORM pg_advisory_xact_lock(hashtextextended('zzerp:operation-seal:' || p_operation_no, 0));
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

-- Keep handoff identity and each actual send/receive milestone immutable.
CREATE FUNCTION protect_handoff_milestones() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    fields TEXT[] := ARRAY['confirmed_by', 'confirmed_at', 'confirmed_ledger_no',
                           'received_by', 'received_at', 'received_ledger_no'];
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Handoff facts cannot be deleted' USING ERRCODE = '55000';
    END IF;
    IF (to_jsonb(NEW) - fields) IS DISTINCT FROM (to_jsonb(OLD) - fields) OR
       (OLD.confirmed_ledger_no IS NOT NULL AND
        ROW(NEW.confirmed_by, NEW.confirmed_at, NEW.confirmed_ledger_no) IS DISTINCT FROM
        ROW(OLD.confirmed_by, OLD.confirmed_at, OLD.confirmed_ledger_no)) OR
       (OLD.received_ledger_no IS NOT NULL AND
        ROW(NEW.received_by, NEW.received_at, NEW.received_ledger_no) IS DISTINCT FROM
        ROW(OLD.received_by, OLD.received_at, OLD.received_ledger_no)) THEN
        RAISE EXCEPTION 'Handoff identity and existing milestones are immutable' USING ERRCODE = '55000';
    END IF;
    IF NEW.confirmed_ledger_no IS DISTINCT FROM OLD.confirmed_ledger_no THEN
        PERFORM assert_operation_open(NEW.confirmed_ledger_no);
    END IF;
    IF NEW.received_ledger_no IS DISTINCT FROM OLD.received_ledger_no THEN
        PERFORM assert_operation_open(NEW.received_ledger_no);
    END IF;
    RETURN NEW;
END;
$function$;

-- Keep sales confirmation separate from the immutable physical-departure fact.
CREATE FUNCTION protect_shipment_milestones() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    fields TEXT[] := ARRAY['confirmed_by', 'confirmed_at', 'confirmed_ledger_no',
                           'dispatched_by', 'dispatched_at', 'dispatched_ledger_no'];
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Shipment facts cannot be deleted' USING ERRCODE = '55000';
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
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id, source.stock_in_transit_id) IS DISTINCT FROM
       ROW(consumer.stock_in_operation_id, consumer.stock_in_warehouse_id, consumer.stock_in_transit_id) OR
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

-- Allow reservation facts only as part of the original handoff creation.
CREATE FUNCTION check_reservation_open_operation() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    operation_no TEXT;
BEGIN
    SELECT h.created_ledger_no INTO operation_no FROM material_handoff_line l
    JOIN material_handoff h ON h.no = l.handoff_no WHERE l.id = NEW.handoff_line_id;
    PERFORM assert_operation_open(operation_no);
    RETURN NEW;
END;
$function$;

-- Keep actual task, plan, node and material identity stable during scheduling.
CREATE FUNCTION protect_task_identity() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF (to_jsonb(NEW) - ARRAY['due_date', 'processing_route_id']) IS DISTINCT FROM
       (to_jsonb(OLD) - ARRAY['due_date', 'processing_route_id']) THEN
        RAISE EXCEPTION 'A task identity cannot be rewritten after creation' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE TRIGGER processing_route_steps_immutable
BEFORE INSERT OR UPDATE OR DELETE ON processing_route_step
FOR EACH ROW EXECUTE FUNCTION protect_processing_route_steps();

CREATE TRIGGER processing_route_version_immutable
BEFORE UPDATE ON processing_route
FOR EACH ROW EXECUTE FUNCTION protect_processing_route_version();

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

CREATE TRIGGER immutable_inspection
BEFORE UPDATE OR DELETE ON inspection
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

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

CREATE TRIGGER immutable_material_handoff_line
BEFORE UPDATE OR DELETE ON material_handoff_line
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
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity', 'reserved_quantity');

CREATE TRIGGER dimensions_stock_in_warehouse
BEFORE UPDATE ON stock_in_warehouse
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity', 'reserved_quantity');

CREATE TRIGGER dimensions_stock_in_transit
BEFORE UPDATE ON stock_in_transit
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('quantity');

CREATE TRIGGER dimensions_stock_source_balance
BEFORE UPDATE ON stock_source_balance
FOR EACH ROW EXECUTE FUNCTION protect_quantity_dimensions('remaining_quantity', 'reserved_quantity');

CREATE TRIGGER progress_operation_extension
BEFORE INSERT ON stock_progress_operation
FOR EACH ROW EXECUTE FUNCTION protect_progress_extension();

CREATE TRIGGER progress_process_extension
BEFORE INSERT ON stock_progress_process
FOR EACH ROW EXECUTE FUNCTION protect_progress_extension();

CREATE TRIGGER reservation_release_immutable
BEFORE UPDATE OR DELETE ON stock_reservation
FOR EACH ROW EXECUTE FUNCTION protect_reservation_release();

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

CREATE TRIGGER open_operation_material_handoff
BEFORE INSERT ON material_handoff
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

CREATE TRIGGER open_operation_material_handoff_line
BEFORE INSERT ON material_handoff_line
FOR EACH ROW EXECUTE FUNCTION require_open_operation('material_handoff', 'handoff_no');

CREATE TRIGGER open_operation_sales_shipment_item
BEFORE INSERT ON sales_shipment_item
FOR EACH ROW EXECUTE FUNCTION require_open_operation('sales_shipment', 'shipment_no');

CREATE TRIGGER open_operation_sales_shipment_line
BEFORE INSERT ON sales_shipment_line
FOR EACH ROW EXECUTE FUNCTION require_open_operation('sales_shipment', 'shipment_no');

CREATE TRIGGER handoff_milestones
BEFORE UPDATE OR DELETE ON material_handoff
FOR EACH ROW EXECUTE FUNCTION protect_handoff_milestones();

CREATE TRIGGER shipment_milestones
BEFORE UPDATE OR DELETE ON sales_shipment
FOR EACH ROW EXECUTE FUNCTION protect_shipment_milestones();

CREATE TRIGGER consumption_references
BEFORE INSERT ON material_stock_consumption
FOR EACH ROW EXECUTE FUNCTION check_consumption_references();

CREATE TRIGGER reservation_open_operation
BEFORE INSERT ON stock_reservation
FOR EACH ROW EXECUTE FUNCTION check_reservation_open_operation();

CREATE TRIGGER task_identity
BEFORE UPDATE ON operation_task
FOR EACH ROW EXECUTE FUNCTION protect_task_identity();

CREATE TRIGGER source_projection_history
BEFORE DELETE ON stock_source_balance
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

-- Keep an actual route ID permanently tied to the same product edition.
CREATE FUNCTION protect_route_identity() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW IS DISTINCT FROM OLD THEN
        RAISE EXCEPTION 'A route cannot be reassigned to another product edition' USING ERRCODE = '55000';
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
       EXISTS (SELECT 1 FROM material_handoff_line WHERE target_warehouse_code = OLD.code) THEN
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
