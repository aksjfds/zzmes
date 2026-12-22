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
       EXISTS (SELECT 1 FROM stock_in_transit WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.processing_record WHERE prior_progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.material_move_line WHERE target_progress_id = NEW.progress_id) THEN
        RAISE EXCEPTION 'Referenced progress cannot acquire extra completed operations or processes' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

-- Preserve reservation identity and record release only once.
CREATE FUNCTION protect_reservation_release() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    reversal_no TEXT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Reservation facts cannot be deleted' USING ERRCODE = '55000';
    END IF;
    IF OLD.released_at IS NOT NULL AND NEW.released_at IS NULL
       AND (to_jsonb(NEW) - 'released_at') = (to_jsonb(OLD) - 'released_at') THEN
        SELECT r.reversal_ledger_no INTO reversal_no FROM operation_ledger_line l
        JOIN operation_reversal r ON r.original_ledger_no = l.ledger_no
        JOIN operation_ledger_line inverse ON inverse.ledger_no = r.reversal_ledger_no
            AND inverse.reservation_id = l.reservation_id
        LEFT JOIN operation_ledger sealed ON sealed.no = r.reversal_ledger_no
        WHERE l.reservation_id = OLD.id AND l.reserved_quantity_delta = -OLD.quantity
          AND inverse.reserved_quantity_delta = OLD.quantity AND sealed.no IS NULL;
        PERFORM assert_operation_open(reversal_no);
        RETURN NEW;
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
    ELSIF OLD.sent_at IS NULL AND NEW.sent_at IS NOT NULL AND NEW.received_at IS NULL
       AND to_jsonb(NEW) - ARRAY['sent_by', 'sent_at', 'sent_ledger_no', 'qc_department_code']
         = to_jsonb(OLD) - ARRAY['sent_by', 'sent_at', 'sent_ledger_no', 'qc_department_code'] THEN
        PERFORM assert_operation_open(NEW.sent_ledger_no);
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
    IF NEW.inspection_no IS NOT NULL THEN
        SELECT created_ledger_no INTO operation_no FROM inspection WHERE no = NEW.inspection_no;
    ELSE
        SELECT h.created_ledger_no INTO operation_no FROM material_move_line l
        JOIN material_move h ON h.no = l.move_no WHERE l.id = NEW.move_line_id;
    END IF;
    PERFORM assert_operation_open(operation_no);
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
    IF (NEW.id, NEW.product_code, NEW.version, NEW.edition)
       IS DISTINCT FROM (OLD.id, OLD.product_code, OLD.version, OLD.edition) THEN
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
