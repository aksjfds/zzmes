-- Run in one transaction. Main-flow repairs still require QC.
SET LOCAL search_path TO public;
SET LOCAL lock_timeout = '5s';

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
          AND (prior.inspection_no IS NULL OR EXISTS (
              SELECT 1 FROM inspection i WHERE i.no = prior.inspection_no AND i.inspection_type = 'process'
          ))
          AND NOT EXISTS (
              SELECT 1 FROM inspection WHERE processing_record_no = p.no AND reversed_by IS NULL
          );
    ELSE
        SELECT i.received_quantity INTO expected_quantity
        FROM quality_assignment q JOIN inspection i ON i.no = q.inspection_no
        JOIN users u ON u.id = NEW.created_by AND u.enabled AND u.deleted_at IS NULL
          AND u.role = 'production' AND u.department_code = 'qc' AND u.position IN ('supervisor', 'clerk')
        WHERE q.no = NEW.quality_assignment_no AND i.no = NEW.inspection_no
          AND i.task_id = NEW.task_id AND i.stock_id = NEW.stock_id
          AND i.processing_record_no IS NOT DISTINCT FROM NEW.processing_record_no FOR SHARE OF u;
    END IF;
    IF expected_quantity IS DISTINCT FROM
       NEW.passed_quantity + NEW.repair_quantity + NEW.scrap_quantity + NEW.lost_quantity THEN
        RAISE EXCEPTION 'Result must match the execution, inspection, operator and full quantity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;
