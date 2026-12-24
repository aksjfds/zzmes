-- 已取消的历史单据允许保留原有空发出信息。不得自动发出存量待处理单。
BEGIN;
SET LOCAL lock_timeout = '5s';
ALTER TABLE inspection DROP CONSTRAINT ck_inspection_send,
    ADD CONSTRAINT ck_inspection_send CHECK ((sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) AND (sent_at IS NOT NULL OR reversed_by IS NOT NULL) AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at)));
ALTER TABLE material_move DROP CONSTRAINT ck_material_move_send,
    ADD CONSTRAINT ck_material_move_send CHECK ((sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) AND (sent_at IS NOT NULL OR reversed_by IS NOT NULL) AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at)));

CREATE OR REPLACE FUNCTION require_open_operation() RETURNS TRIGGER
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
