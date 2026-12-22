BEGIN;
CREATE TABLE purchase_order (
    no TEXT PRIMARY KEY,
    task_id BIGINT NOT NULL CONSTRAINT purchase_order_task_id_fkey REFERENCES operation_task(id),
    quantity BIGINT NOT NULL CONSTRAINT ck_purchase_order_quantity CHECK (quantity BETWEEN 1 AND 9007199254740991)
);
CREATE INDEX idx_purchase_order_task ON purchase_order(task_id);

CREATE TABLE purchase_receipt (
    ledger_no TEXT PRIMARY KEY CONSTRAINT purchase_receipt_ledger_no_fkey REFERENCES operation_ledger(no) DEFERRABLE INITIALLY DEFERRED,
    purchase_no TEXT NOT NULL CONSTRAINT purchase_receipt_purchase_no_fkey REFERENCES purchase_order(no),
    warehouse_code TEXT NOT NULL CONSTRAINT purchase_receipt_warehouse_code_fkey REFERENCES warehouse_bin(code),
    received BIGINT NOT NULL,
    accepted BIGINT NOT NULL,
    returned BIGINT NOT NULL,
    note TEXT,
    CONSTRAINT ck_purchase_receipt_quantities CHECK (received BETWEEN 1 AND 9007199254740991 AND accepted >= 0 AND returned >= 0 AND received = accepted + returned),
    CONSTRAINT ck_purchase_receipt_note CHECK (length(note) <= 1000 AND (returned = 0 OR coalesce(btrim(note), '') <> ''))
);
CREATE INDEX idx_purchase_receipt_order ON purchase_receipt(purchase_no);
CREATE INDEX idx_purchase_receipt_bin ON purchase_receipt(warehouse_code);
CREATE TRIGGER immutable_purchase_order BEFORE UPDATE OR DELETE ON purchase_order
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();
CREATE TRIGGER immutable_purchase_receipt BEFORE UPDATE OR DELETE ON purchase_receipt
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

UPDATE product_operation_node SET name='外购入库' WHERE code='OP-BUY';
-- Only convert the unstarted development fixture. Never discard scheduled or referenced work.
DO $$
DECLARE
    rid bigint;
    buy constant text := '9c1c2912-ce61-4833-aed0-3dd0b3a2affa';
    qc constant text := 'b5019678-81a5-4472-9254-a09d68c1aaf8';
    wh constant text := 'f3b3794f-3015-414e-85ad-d6a55fb7f605';
BEGIN
    SELECT id INTO STRICT rid FROM product_route WHERE product_code='Z8739' AND version='B' AND edition='01';
    IF EXISTS (SELECT FROM operation_task WHERE route_id=rid AND node_code IN (qc,buy)
               AND (due_date IS NOT NULL OR process_set_id IS NOT NULL OR plan_type <> 'production'))
       OR EXISTS (SELECT FROM stock_progress WHERE route_id=rid)
       OR EXISTS (SELECT FROM stocking_plan_item WHERE route_id=rid)
    THEN RAISE EXCEPTION 'Existing work requires route review'; END IF;
    UPDATE product_route_edge SET source_node_code=buy,
        display=jsonb_set(jsonb_set(jsonb_set(display,'{source_anchor_id}',to_jsonb(buy||'_1')),
                  '{points,0,x}','294'),'{start_point,x}','294')
        WHERE route_id=rid AND code='e8ceaad4-707b-4152-874c-b2fd903cd3c3' AND source_node_code=wh;
    IF NOT FOUND THEN RAISE EXCEPTION 'Unexpected development route'; END IF;
    DELETE FROM product_route_edge WHERE route_id=rid AND
        (source_node_code,target_node_code) IN ((buy,qc),(qc,wh));
    DELETE FROM operation_task WHERE route_id=rid AND node_code=qc AND operation_node_code='OP-QC-FQC';
    DELETE FROM product_route_node WHERE route_id=rid AND code IN (qc,wh);
    UPDATE product_route_node SET display=jsonb_set(display,'{label}','"外购入库"')
        WHERE route_id=rid AND code=buy AND operation_node_code='OP-BUY';
END $$;
COMMIT;
