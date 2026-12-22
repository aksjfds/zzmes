BEGIN;
SET LOCAL lock_timeout = '5s';
ALTER TABLE public.customer_order ADD COLUMN upstream_no TEXT;
COMMIT;
