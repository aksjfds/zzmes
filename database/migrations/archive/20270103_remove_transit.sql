-- Remove the retired balance only when no historical references exist.
BEGIN;
SET LOCAL search_path = public, pg_catalog;
SET LOCAL lock_timeout = '5s';
LOCK TABLE stock_in_transit, operation_ledger_line, stock_source_balance IN ACCESS EXCLUSIVE MODE;
DO $guard$
BEGIN
    IF EXISTS (SELECT FROM stock_in_transit)
       OR EXISTS (SELECT FROM operation_ledger_line WHERE stock_in_transit_id IS NOT NULL)
       OR EXISTS (SELECT FROM stock_source_balance WHERE stock_in_transit_id IS NOT NULL) THEN
        RAISE EXCEPTION 'Historical transit stock exists. Migration aborted.';
    END IF;
END;
$guard$;

ALTER TABLE operation_ledger_line DROP COLUMN stock_in_transit_id;
ALTER TABLE operation_ledger_line ADD CONSTRAINT ck_operation_ledger_line_quantity_delta_12 CHECK ((quantity_delta <> 0 AND reserved_quantity_delta = 0 AND delivered_quantity_delta = 0 AND num_nonnulls(stock_in_operation_id, stock_in_warehouse_id) = 1 AND reservation_id IS NULL AND order_item_id IS NULL) OR (quantity_delta = 0 AND reserved_quantity_delta <> 0 AND delivered_quantity_delta = 0 AND num_nonnulls(stock_in_operation_id, stock_in_warehouse_id) = 1 AND reservation_id IS NOT NULL AND order_item_id IS NULL) OR (quantity_delta = 0 AND reserved_quantity_delta = 0 AND delivered_quantity_delta <> 0 AND num_nonnulls(stock_in_operation_id, stock_in_warehouse_id, reservation_id) = 0 AND order_item_id IS NOT NULL));

ALTER TABLE stock_source_balance DROP COLUMN stock_in_transit_id;
ALTER TABLE stock_source_balance ADD CONSTRAINT ck_stock_source_balance_num_nonnulls_5 CHECK (num_nonnulls(stock_in_operation_id, stock_in_warehouse_id) = 1);

DROP TABLE stock_in_transit;
DROP FUNCTION check_transit_reference();

CREATE OR REPLACE FUNCTION check_source_balance_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.remaining_quantity <= OLD.remaining_quantity THEN
        RETURN NEW;
    END IF;
    SELECT * INTO source FROM operation_ledger_line WHERE id = NEW.source_ledger_line_id;
    IF source.quantity_delta IS NULL OR source.quantity_delta <= 0 OR
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id) IS DISTINCT FROM
       ROW(NEW.stock_in_operation_id, NEW.stock_in_warehouse_id) OR
       NEW.remaining_quantity > source.quantity_delta THEN
        RAISE EXCEPTION 'Source projection must reference its real physical credit' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_reservation_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
    line material_move_line%ROWTYPE;
BEGIN
    SELECT * INTO source FROM operation_ledger_line WHERE id = NEW.source_ledger_line_id;
    IF NEW.inspection_no IS NOT NULL THEN
        IF NOT EXISTS (
            SELECT 1 FROM inspection i JOIN stock_in_operation b ON b.id = source.stock_in_operation_id
            WHERE i.no = NEW.inspection_no AND i.created_ledger_no = source.ledger_no
              AND i.task_id = b.task_id AND i.stock_id = b.stock_id
              AND source.quantity_delta = NEW.quantity AND b.work_status = 'pending_inspection'
        ) THEN
            RAISE EXCEPTION 'Invalid inspection reservation' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    SELECT * INTO line FROM material_move_line WHERE id = NEW.move_line_id;
    IF source.quantity_delta IS NULL OR source.quantity_delta <= 0 OR
       source.stock_in_operation_id IS DISTINCT FROM line.source_stock_in_operation_id OR
       source.stock_in_warehouse_id IS DISTINCT FROM line.source_stock_in_warehouse_id THEN
        RAISE EXCEPTION 'Reservation does not protect the actual handoff source' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_ledger_reservation_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    source operation_ledger_line%ROWTYPE;
BEGIN
    IF NEW.reservation_id IS NULL THEN RETURN NEW; END IF;
    SELECT l.* INTO source FROM stock_reservation r
    JOIN operation_ledger_line l ON l.id = r.source_ledger_line_id WHERE r.id = NEW.reservation_id;
    IF source.id IS NULL OR
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id) IS DISTINCT FROM
       ROW(NEW.stock_in_operation_id, NEW.stock_in_warehouse_id) THEN
        RAISE EXCEPTION 'Reservation movement must use the protected physical position' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION protect_progress_extension() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    PERFORM 1 FROM stock_progress WHERE id = NEW.progress_id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM stock_in_operation WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM stock_in_warehouse WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.processing_record WHERE prior_progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.material_move_line WHERE target_progress_id = NEW.progress_id) THEN
        RAISE EXCEPTION 'Referenced progress cannot acquire extra completed operations or processes' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_consumption_references() RETURNS TRIGGER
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
       ROW(source.stock_in_operation_id, source.stock_in_warehouse_id) IS DISTINCT FROM
       ROW(consumer.stock_in_operation_id, consumer.stock_in_warehouse_id) OR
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

COMMIT;
