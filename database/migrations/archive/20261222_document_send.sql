BEGIN;
LOCK TABLE inspection, material_move IN ACCESS EXCLUSIVE MODE;

ALTER TABLE inspection ADD COLUMN sent_by BIGINT, ADD COLUMN sent_at TIMESTAMPTZ, ADD COLUMN sent_ledger_no TEXT;
-- Legacy documents were issued by their creation operation.
ALTER TABLE inspection DISABLE TRIGGER inspection_confirmation;
UPDATE inspection SET sent_by = created_by, sent_at = created_at, sent_ledger_no = created_ledger_no;
ALTER TABLE inspection ENABLE TRIGGER inspection_confirmation;
ALTER TABLE inspection ADD CONSTRAINT ck_inspection_send CHECK ((sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at)));
CREATE INDEX idx_inspection_sent_ledger ON inspection (sent_ledger_no) WHERE sent_ledger_no IS NOT NULL;
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_sent_ledger FOREIGN KEY (sent_ledger_no, sent_by, sent_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
CREATE OR REPLACE VIEW mes_active.inspection AS SELECT * FROM public.inspection WHERE reversed_by IS NULL;

ALTER TABLE material_move ADD COLUMN sent_by BIGINT, ADD COLUMN sent_at TIMESTAMPTZ, ADD COLUMN sent_ledger_no TEXT;
-- Legacy documents were issued by their creation operation.
ALTER TABLE material_move DISABLE TRIGGER document_confirmation;
UPDATE material_move SET sent_by = created_by, sent_at = created_at, sent_ledger_no = created_ledger_no;
ALTER TABLE material_move ENABLE TRIGGER document_confirmation;
ALTER TABLE material_move ADD CONSTRAINT ck_material_move_send CHECK ((sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at)));
CREATE INDEX idx_material_move_sent_ledger ON material_move (sent_ledger_no) WHERE sent_ledger_no IS NOT NULL;
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_sent_ledger FOREIGN KEY (sent_ledger_no, sent_by, sent_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
CREATE OR REPLACE VIEW mes_active.material_move AS SELECT * FROM public.material_move WHERE reversed_by IS NULL;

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

COMMIT;
