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
