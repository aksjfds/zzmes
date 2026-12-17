BEGIN;
ALTER TABLE operation_ledger ADD COLUMN receipt_note TEXT;
ALTER TABLE operation_ledger ADD CONSTRAINT ck_operation_ledger_receipt_note CHECK (receipt_note IS NULL OR (action_kind IN ('inspection_receive', 'qc_direct_transfer_receive', 'material_move_receive') AND length(btrim(receipt_note)) BETWEEN 1 AND 1000));
ALTER TABLE operation_ledger_line ADD COLUMN receipt_lost_quantity BIGINT NOT NULL DEFAULT 0;
ALTER TABLE operation_ledger_line ADD CONSTRAINT ck_operation_ledger_line_receipt_lost_quantity CHECK (receipt_lost_quantity = 0 OR (reservation_id IS NOT NULL AND receipt_lost_quantity BETWEEN 1 AND -reserved_quantity_delta));
ALTER TABLE inspection ADD COLUMN received_quantity BIGINT;
ALTER TABLE inspection DISABLE TRIGGER inspection_confirmation;
UPDATE inspection SET received_quantity=quantity WHERE received_at IS NOT NULL;
ALTER TABLE inspection ENABLE TRIGGER inspection_confirmation;
CREATE OR REPLACE VIEW mes_active.inspection AS SELECT * FROM public.inspection WHERE reversed_by IS NULL;
ALTER TABLE inspection ADD CONSTRAINT ck_inspection_received_quantity CHECK ((received_at IS NULL) = (received_quantity IS NULL) AND received_quantity BETWEEN 1 AND quantity);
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
        JOIN users u ON u.worker_code = q.inspector_worker_code
        WHERE q.no = NEW.quality_assignment_no AND u.id = NEW.created_by AND i.no = NEW.inspection_no
          AND i.task_id = NEW.task_id AND i.stock_id = NEW.stock_id
          AND i.processing_record_no IS NOT DISTINCT FROM NEW.processing_record_no FOR SHARE OF u;
    END IF;
    IF expected_quantity IS DISTINCT FROM
       NEW.passed_quantity + NEW.repair_quantity + NEW.scrap_quantity + NEW.lost_quantity THEN
        RAISE EXCEPTION 'Result must match the execution, inspection, worker and full quantity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;
CREATE OR REPLACE FUNCTION protect_document_confirmation() RETURNS TRIGGER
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
COMMIT;
