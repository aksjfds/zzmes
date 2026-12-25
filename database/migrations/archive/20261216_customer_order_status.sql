BEGIN;
SET LOCAL lock_timeout = '5s';

ALTER TABLE customer_order ADD COLUMN status TEXT;

UPDATE customer_order AS orders
SET status = CASE
    WHEN orders.closed_at IS NOT NULL THEN 'closed'
    WHEN EXISTS (SELECT 1 FROM customer_order_item WHERE order_no = orders.no)
         AND NOT EXISTS (
             SELECT 1 FROM customer_order_item
             WHERE order_no = orders.no AND delivered_quantity < quantity
         ) THEN 'completed'
    ELSE 'published'
END;

ALTER TABLE customer_order
    ALTER COLUMN status SET DEFAULT 'draft',
    ALTER COLUMN status SET NOT NULL,
    ADD CONSTRAINT ck_customer_order_status CHECK (status IN ('draft', 'published', 'cancelled', 'completed', 'closed')),
    ADD CONSTRAINT ck_customer_order_closed_status CHECK ((status = 'closed') = (closed_at IS NOT NULL));

COMMIT;
