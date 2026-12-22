BEGIN;
ALTER TABLE operation_ledger
    DROP CONSTRAINT ck_operation_ledger_receipt_note,
    ADD CONSTRAINT ck_operation_ledger_receipt_note CHECK (
        receipt_note IS NULL OR (
            action_kind IN ('inspection_receive', 'qc_direct_transfer_receive', 'material_move_receive', 'manual_stock')
            AND length(btrim(receipt_note)) BETWEEN 1 AND 1000
        )
    );
COMMIT;
