BEGIN;
CREATE TABLE operation_reversal (
    original_ledger_no TEXT NOT NULL,
    reversal_ledger_no TEXT NOT NULL,
    operator_id BIGINT NOT NULL,
    reversed_at TIMESTAMPTZ NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (original_ledger_no),
    CONSTRAINT uq_operation_reversal_ledger UNIQUE (reversal_ledger_no),
    CONSTRAINT ck_operation_reversal_different CHECK (original_ledger_no <> reversal_ledger_no),
    CONSTRAINT ck_operation_reversal_reason CHECK (length(btrim(reason)) BETWEEN 1 AND 500)
);
ALTER TABLE assignment ADD COLUMN reversed_by TEXT;
CREATE INDEX idx_assignment_reversed_by ON assignment (reversed_by) WHERE reversed_by IS NOT NULL;
ALTER TABLE repair ADD COLUMN reversed_by TEXT;
CREATE INDEX idx_repair_reversed_by ON repair (reversed_by) WHERE reversed_by IS NOT NULL;
ALTER TABLE processing_record ADD COLUMN reversed_by TEXT;
ALTER TABLE processing_record DROP CONSTRAINT uq_processing_record_repair_no;
CREATE INDEX idx_processing_record_reversed_by ON processing_record (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_processing_record_repair_no ON processing_record (repair_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_processing_record_repair_no_history ON processing_record (repair_no);
DROP INDEX uq_processing_record_assignment_no_active;
CREATE UNIQUE INDEX uq_processing_record_assignment_no_active ON processing_record (assignment_no) WHERE repair_no IS NULL AND reversed_by IS NULL;
DROP INDEX uq_repair_process_result;
CREATE UNIQUE INDEX uq_repair_process_result ON repair (source_inspection_result_no) WHERE assignment_no IS NOT NULL AND reversed_by IS NULL;
ALTER TABLE inspection ADD COLUMN reversed_by TEXT;
ALTER TABLE inspection DROP CONSTRAINT uq_inspection_processing_record_no;
CREATE INDEX idx_inspection_reversed_by ON inspection (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_inspection_processing_record_no ON inspection (processing_record_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_processing_record_no_history ON inspection (processing_record_no);
ALTER TABLE quality_assignment ADD COLUMN reversed_by TEXT;
ALTER TABLE quality_assignment DROP CONSTRAINT uq_quality_assignment_inspection_no;
CREATE INDEX idx_quality_assignment_reversed_by ON quality_assignment (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_quality_assignment_inspection_no ON quality_assignment (inspection_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_quality_assignment_inspection_no_history ON quality_assignment (inspection_no);
ALTER TABLE inspection_result ADD COLUMN reversed_by TEXT;
ALTER TABLE inspection_result DROP CONSTRAINT uq_inspection_result_processing_record_no;
ALTER TABLE inspection_result DROP CONSTRAINT uq_inspection_result_quality_assignment_no;
ALTER TABLE inspection_result DROP CONSTRAINT uq_inspection_result_inspection_no;
CREATE INDEX idx_inspection_result_reversed_by ON inspection_result (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_inspection_result_processing_record_no ON inspection_result (processing_record_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_result_processing_record_no_history ON inspection_result (processing_record_no);
CREATE UNIQUE INDEX uq_inspection_result_quality_assignment_no ON inspection_result (quality_assignment_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_result_quality_assignment_no_history ON inspection_result (quality_assignment_no);
CREATE UNIQUE INDEX uq_inspection_result_inspection_no ON inspection_result (inspection_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_result_inspection_no_history ON inspection_result (inspection_no);
ALTER TABLE material_request ADD COLUMN reversed_by TEXT;
CREATE INDEX idx_material_request_reversed_by ON material_request (reversed_by) WHERE reversed_by IS NOT NULL;
ALTER TABLE material_handoff ADD COLUMN reversed_by TEXT;
ALTER TABLE material_handoff DROP CONSTRAINT uq_material_handoff_request_no;
CREATE INDEX idx_material_handoff_reversed_by ON material_handoff (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_material_handoff_request_no ON material_handoff (request_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_material_handoff_request_no_history ON material_handoff (request_no);
ALTER TABLE material_handoff_line ADD COLUMN reversed_by TEXT;
ALTER TABLE material_handoff_line DROP CONSTRAINT uq_material_handoff_line_request_item_id;
CREATE INDEX idx_material_handoff_line_reversed_by ON material_handoff_line (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_material_handoff_line_request_item_id ON material_handoff_line (request_item_id) WHERE reversed_by IS NULL;
CREATE INDEX idx_material_handoff_line_request_item_id_history ON material_handoff_line (request_item_id);
ALTER TABLE sales_shipment ADD COLUMN reversed_by TEXT;
CREATE INDEX idx_sales_shipment_reversed_by ON sales_shipment (reversed_by) WHERE reversed_by IS NOT NULL;
ALTER TABLE assignment DROP CONSTRAINT fk_assignment_task_id_process_set_id;
ALTER TABLE operation_reversal ADD CONSTRAINT fk_operation_reversal_original FOREIGN KEY (original_ledger_no) REFERENCES operation_ledger (no);
ALTER TABLE operation_reversal ADD CONSTRAINT fk_operation_reversal_ledger FOREIGN KEY (reversal_ledger_no, operator_id, reversed_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE repair ADD CONSTRAINT fk_repair_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE quality_assignment ADD CONSTRAINT fk_quality_assignment_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE material_request ADD CONSTRAINT fk_material_request_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE material_handoff ADD CONSTRAINT fk_material_handoff_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE material_handoff_line ADD CONSTRAINT fk_material_handoff_line_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);

CREATE OR REPLACE FUNCTION check_repair_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    origin inspection_result%ROWTYPE;
    expected_assignment TEXT;
BEGIN
    SELECT * INTO origin FROM inspection_result WHERE no = NEW.source_inspection_result_no FOR UPDATE;
    IF NOT FOUND OR origin.task_id <> NEW.task_id OR origin.stock_id <> NEW.output_stock_id OR
       NEW.quantity + (SELECT COALESCE(sum(quantity), 0) FROM repair
                       WHERE source_inspection_result_no = origin.no AND reversed_by IS NULL) > origin.repair_quantity THEN
        RAISE EXCEPTION 'Repair exceeds the rejected material' USING ERRCODE = '23514';
    END IF;
    SELECT assignment_no INTO expected_assignment FROM processing_record WHERE no = origin.processing_record_no;
    IF expected_assignment IS DISTINCT FROM NEW.assignment_no OR
       (NEW.assignment_no IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM assignment WHERE no = NEW.assignment_no AND process_code = NEW.process_code
       )) THEN
        RAISE EXCEPTION 'Repair must retain the original process assignment' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM process p JOIN worker w ON w.workshop_code = p.workshop_code
        JOIN operation_task t ON t.department_code = p.department_code
        WHERE w.code = NEW.worker_code AND p.code = NEW.process_code AND t.id = NEW.task_id FOR SHARE OF p, w
    ) THEN
        RAISE EXCEPTION 'Repair worker and process must match the task department' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION check_inspection_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.processing_record_no IS NOT NULL THEN
        PERFORM 1 FROM processing_record WHERE no = NEW.processing_record_no FOR UPDATE;
        IF EXISTS (SELECT 1 FROM inspection_result WHERE processing_record_no = NEW.processing_record_no AND reversed_by IS NULL) THEN
            RAISE EXCEPTION 'A completed result cannot acquire an inspection' USING ERRCODE = '23514';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM processing_record p
            LEFT JOIN assignment a ON a.no = p.assignment_no
            LEFT JOIN repair r ON r.no = p.repair_no
            LEFT JOIN inspection_result prior ON prior.no = r.source_inspection_result_no
            LEFT JOIN inspection i ON i.no = prior.inspection_no
            WHERE p.no = NEW.processing_record_no
              AND COALESCE(r.task_id, a.task_id) = NEW.task_id
              AND COALESCE(r.output_stock_id, a.output_stock_id) = NEW.stock_id
              AND COALESCE(r.quantity, a.quantity) = NEW.quantity
              AND (p.assignment_no IS NULL) = (NEW.inspection_type = 'main')
              AND (p.repair_no IS NULL OR (i.qc_task_id = NEW.qc_task_id AND i.qc_node_code = NEW.qc_node_code))
        ) THEN
            RAISE EXCEPTION 'Inspection differs from its actual execution' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF NEW.inspection_type = 'main' AND NOT EXISTS (
        SELECT 1 FROM operation_task q JOIN operation_task t
          ON t.plan_type = q.plan_type AND t.plan_id = q.plan_id AND t.route_id = q.route_id
        WHERE t.id = NEW.task_id AND q.id = NEW.qc_task_id AND q.department_code = 'qc'
          AND q.operation_node_code = NEW.qc_node_code
    ) THEN
        RAISE EXCEPTION 'Main inspection must match the QC task' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;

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
        SELECT i.quantity INTO expected_quantity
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

CREATE OR REPLACE FUNCTION protect_result_transfer_reference() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.inspection_result_no IS NULL THEN RETURN NEW; END IF;
    PERFORM 1 FROM inspection_result WHERE no = NEW.inspection_result_no FOR UPDATE;
    IF EXISTS (
        SELECT 1 FROM material_handoff_line
        WHERE inspection_result_no = NEW.inspection_result_no AND result_type = NEW.result_type
          AND handoff_no <> NEW.handoff_no AND reversed_by IS NULL
    ) THEN
        RAISE EXCEPTION 'This complete result category already has another handoff' USING ERRCODE = '23505';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION assert_reversal_open(p_original TEXT, p_reversal TEXT) RETURNS VOID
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

CREATE OR REPLACE FUNCTION reject_fact_change() RETURNS TRIGGER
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
        IF TG_TABLE_NAME = 'material_handoff_line' THEN
            SELECT created_ledger_no INTO original_no FROM public.material_handoff WHERE no = OLD.handoff_no;
        ELSE
            original_no := to_jsonb(OLD)->>'created_ledger_no';
        END IF;
        PERFORM assert_reversal_open(original_no, reversal_no);
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Committed fact rows in % cannot be overwritten or deleted', TG_TABLE_NAME USING ERRCODE = '55000';
END;
$function$;

CREATE OR REPLACE FUNCTION protect_reservation_release() RETURNS TRIGGER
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

CREATE OR REPLACE FUNCTION require_open_operation() RETURNS TRIGGER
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

CREATE OR REPLACE FUNCTION protect_handoff_milestones() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
DECLARE
    fields TEXT[] := ARRAY['confirmed_by', 'confirmed_at', 'confirmed_ledger_no',
                           'received_by', 'received_at', 'received_ledger_no'];
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Handoff facts cannot be deleted' USING ERRCODE = '55000';
    END IF;
    IF OLD.reversed_by IS NOT NULL THEN
        RAISE EXCEPTION 'Reversed document cannot be updated' USING ERRCODE = '55000';
    END IF;
    IF NEW.reversed_by IS NOT NULL AND OLD.confirmed_ledger_no IS NULL AND OLD.received_ledger_no IS NULL
       AND to_jsonb(NEW) - 'reversed_by' = to_jsonb(OLD) - 'reversed_by' THEN
        PERFORM assert_reversal_open(OLD.created_ledger_no, NEW.reversed_by);
        RETURN NEW;
    END IF;
    IF OLD.confirmed_ledger_no IS NOT NULL AND OLD.received_ledger_no IS NULL
       AND ROW(NEW.confirmed_by, NEW.confirmed_at, NEW.confirmed_ledger_no) IS NULL
       AND to_jsonb(NEW) - fields[1:3] = to_jsonb(OLD) - fields[1:3] THEN
        PERFORM assert_reversal_open(OLD.confirmed_ledger_no, NULL);
        RETURN NEW;
    END IF;
    IF OLD.received_ledger_no IS NOT NULL AND ROW(NEW.received_by, NEW.received_at, NEW.received_ledger_no) IS NULL
       AND to_jsonb(NEW) - fields[4:6] = to_jsonb(OLD) - fields[4:6] THEN
        PERFORM assert_reversal_open(OLD.received_ledger_no, NULL);
        RETURN NEW;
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

CREATE OR REPLACE FUNCTION protect_shipment_milestones() RETURNS TRIGGER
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
    IF OLD.confirmed_ledger_no IS NOT NULL AND OLD.dispatched_ledger_no IS NULL
       AND ROW(NEW.confirmed_by, NEW.confirmed_at, NEW.confirmed_ledger_no) IS NULL
       AND to_jsonb(NEW) - fields[1:3] = to_jsonb(OLD) - fields[1:3] THEN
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

CREATE OR REPLACE FUNCTION protect_task_identity() RETURNS TRIGGER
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

CREATE TRIGGER immutable_operation_reversal
BEFORE UPDATE OR DELETE ON operation_reversal
FOR EACH ROW EXECUTE FUNCTION reject_fact_change();

CREATE TRIGGER open_operation_reversal
BEFORE INSERT ON operation_reversal
FOR EACH ROW EXECUTE FUNCTION require_open_operation('reversal_ledger_no');

CREATE OR REPLACE FUNCTION protect_process_set_members() RETURNS TRIGGER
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

CREATE OR REPLACE FUNCTION protect_process_set_version() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW IS NOT DISTINCT FROM OLD THEN RETURN NEW; END IF;
    IF EXISTS (SELECT 1 FROM public.assignment WHERE process_set_id = OLD.id) THEN
        RAISE EXCEPTION 'Used process set versions are immutable' USING ERRCODE = '55000';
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
       EXISTS (SELECT 1 FROM stock_in_transit WHERE progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.processing_record WHERE prior_progress_id = NEW.progress_id) OR
       EXISTS (SELECT 1 FROM public.material_handoff_line WHERE target_progress_id = NEW.progress_id) THEN
        RAISE EXCEPTION 'Referenced progress cannot acquire extra completed operations or processes' USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION protect_warehouse_custody() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    IF NEW.department_code = OLD.department_code THEN RETURN NEW; END IF;
    IF EXISTS (SELECT 1 FROM stock_in_warehouse WHERE warehouse_code = OLD.code) OR
       EXISTS (SELECT 1 FROM public.material_handoff_line WHERE target_warehouse_code = OLD.code) THEN
        RAISE EXCEPTION 'Referenced warehouse custody cannot rewrite material history' USING ERRCODE = '23503';
    END IF;
    RETURN NEW;
END;
$function$;

-- 业务会话只读写有效单据，审计会话直接读取 public 的完整历史。
CREATE SCHEMA IF NOT EXISTS mes_active;

CREATE VIEW mes_active.assignment AS SELECT * FROM public.assignment WHERE reversed_by IS NULL;
CREATE VIEW mes_active.repair AS SELECT * FROM public.repair WHERE reversed_by IS NULL;
CREATE VIEW mes_active.processing_record AS SELECT * FROM public.processing_record WHERE reversed_by IS NULL;
CREATE VIEW mes_active.inspection AS SELECT * FROM public.inspection WHERE reversed_by IS NULL;
CREATE VIEW mes_active.quality_assignment AS SELECT * FROM public.quality_assignment WHERE reversed_by IS NULL;
CREATE VIEW mes_active.inspection_result AS SELECT * FROM public.inspection_result WHERE reversed_by IS NULL;
CREATE VIEW mes_active.material_request AS SELECT * FROM public.material_request WHERE reversed_by IS NULL;
CREATE VIEW mes_active.material_handoff AS SELECT * FROM public.material_handoff WHERE reversed_by IS NULL;
CREATE VIEW mes_active.material_handoff_line AS SELECT * FROM public.material_handoff_line WHERE reversed_by IS NULL;
CREATE VIEW mes_active.sales_shipment AS SELECT * FROM public.sales_shipment WHERE reversed_by IS NULL;

CREATE VIEW mes_active.assignment_item AS SELECT * FROM public.assignment_item
WHERE assignment_no IN (SELECT no FROM mes_active.assignment);
CREATE VIEW mes_active.repair_item AS SELECT * FROM public.repair_item
WHERE repair_no IN (SELECT no FROM mes_active.repair);
CREATE VIEW mes_active.repair_source AS SELECT * FROM public.repair_source
WHERE repair_no IN (SELECT no FROM mes_active.repair);
CREATE VIEW mes_active.inspection_source AS SELECT * FROM public.inspection_source
WHERE inspection_no IN (SELECT no FROM mes_active.inspection);
CREATE VIEW mes_active.inspection_result_output AS SELECT * FROM public.inspection_result_output
WHERE inspection_result_no IN (SELECT no FROM mes_active.inspection_result);
CREATE VIEW mes_active.material_request_item AS SELECT * FROM public.material_request_item
WHERE request_no IN (SELECT no FROM mes_active.material_request);
CREATE VIEW mes_active.sales_shipment_item AS SELECT * FROM public.sales_shipment_item
WHERE shipment_no IN (SELECT no FROM mes_active.sales_shipment);
CREATE VIEW mes_active.sales_shipment_line AS SELECT * FROM public.sales_shipment_line
WHERE shipment_no IN (SELECT no FROM mes_active.sales_shipment);

COMMIT;
