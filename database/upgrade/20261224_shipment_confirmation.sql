CREATE OR REPLACE FUNCTION public.protect_shipment_milestones() RETURNS TRIGGER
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
    IF OLD.confirmed_ledger_no IS NOT NULL
       AND (OLD.dispatched_ledger_no IS NULL OR OLD.dispatched_ledger_no = OLD.confirmed_ledger_no)
       AND ROW(NEW.confirmed_by, NEW.confirmed_at, NEW.confirmed_ledger_no,
               NEW.dispatched_by, NEW.dispatched_at, NEW.dispatched_ledger_no) IS NULL
       AND to_jsonb(NEW) - fields = to_jsonb(OLD) - fields THEN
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
