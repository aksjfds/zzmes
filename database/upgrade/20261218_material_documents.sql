BEGIN;
SET LOCAL search_path TO public;
LOCK TABLE material_handoff, material_handoff_line, inspection IN ACCESS EXCLUSIVE MODE;
DO $check$
BEGIN
    IF EXISTS (SELECT 1 FROM stock_in_transit WHERE quantity <> 0)
       OR EXISTS (SELECT 1 FROM material_handoff WHERE confirmed_at IS NOT NULL)
       OR EXISTS (SELECT 1 FROM operation_ledger l JOIN inspection i ON i.handoff_no = l.record_no
                  WHERE l.record_kind = 'material_handoff' AND i.no <> i.handoff_no) THEN
        RAISE EXCEPTION 'Existing issue or receipt history needs separate reconciliation';
    END IF;
END;
$check$;
DROP VIEW mes_active.inspection_source;
DROP VIEW mes_active.inspection;
ALTER TABLE inspection DROP CONSTRAINT fk_inspection_handoff_no;
ALTER TABLE material_handoff_line ALTER CONSTRAINT fk_material_handoff_line_handoff_no DEFERRABLE INITIALLY DEFERRED;
-- Only the document key changes. Historical ledger, source and reservation IDs stay untouched.
ALTER TABLE material_handoff DISABLE TRIGGER handoff_milestones;
ALTER TABLE material_handoff_line DISABLE TRIGGER immutable_material_handoff_line;
UPDATE material_handoff h SET no=i.no FROM inspection i WHERE i.handoff_no=h.no AND i.no<>h.no;
UPDATE material_handoff_line l SET handoff_no=i.no FROM inspection i WHERE i.handoff_no=l.handoff_no AND i.no<>l.handoff_no;
SET CONSTRAINTS ALL IMMEDIATE;
ALTER TABLE material_handoff_line ALTER CONSTRAINT fk_material_handoff_line_handoff_no NOT DEFERRABLE;
ALTER TABLE material_handoff_line ENABLE TRIGGER immutable_material_handoff_line;
ALTER TABLE material_handoff DROP CONSTRAINT ck_material_handoff_mode;
UPDATE material_handoff SET transfer_mode='direct' WHERE transfer_mode<>'direct';
ALTER TABLE material_handoff ENABLE TRIGGER handoff_milestones;
ALTER TABLE material_handoff ADD CONSTRAINT ck_material_handoff_mode CHECK (transfer_mode = 'direct');
ALTER TABLE inspection DROP COLUMN handoff_no;
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_document FOREIGN KEY (no) REFERENCES material_handoff (no);
CREATE VIEW mes_active.inspection AS SELECT * FROM public.inspection WHERE reversed_by IS NULL;
CREATE VIEW mes_active.inspection_source AS SELECT * FROM public.inspection_source
WHERE inspection_no IN (SELECT no FROM mes_active.inspection);
CREATE OR REPLACE FUNCTION check_inspection_handoff_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    head material_handoff%ROWTYPE;
BEGIN
    SELECT * INTO head FROM material_handoff WHERE no = NEW.no;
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
    IF head.no IS NULL OR head.created_ledger_no IS DISTINCT FROM NEW.created_ledger_no OR head.handoff_type <> 'inspection' OR head.transfer_mode <> 'direct' OR
       NEW.quantity IS DISTINCT FROM (SELECT sum(quantity) FROM material_handoff_line WHERE handoff_no = NEW.no) OR EXISTS (
           SELECT 1 FROM material_handoff_line WHERE handoff_no = NEW.no AND
           (target_task_id IS DISTINCT FROM NEW.qc_task_id OR
            stock_id IS DISTINCT FROM NEW.stock_id OR target_warehouse_code IS NOT NULL)
       ) THEN
        RAISE EXCEPTION 'Inspection must reference its own complete material lines' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;
COMMIT;
