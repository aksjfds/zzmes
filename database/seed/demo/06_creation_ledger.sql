-- 仅还原可核实的创建事实。历史明细可能已编辑，不把当前值当成创建快照。
LOCK TABLE operation_ledger IN SHARE ROW EXCLUSIVE MODE;

WITH facts AS (
    SELECT 'customer_order' AS kind, 'order_create' AS action, no, created_by, created_at FROM customer_order
    UNION ALL
    SELECT 'production_plan', 'plan_create', no, created_by, created_at FROM production_plan
    UNION ALL
    SELECT 'stocking_plan', 'plan_create', no, created_by, created_at FROM stocking_plan
)
INSERT INTO operation_ledger (
    no, action_kind, record_kind, record_no, actor_id, operated_at,
    request_id, request_digest, result_payload
)
SELECT 'L-' || nextval('operation_ledger_no_seq'), action, kind, no, created_by, created_at,
       gen_random_uuid(), encode(sha256(convert_to('creation-backfill:' || kind || ':' || no, 'UTF8')), 'hex'),
       '{"backfilled":true}'::jsonb
FROM facts f
WHERE NOT EXISTS (
    SELECT 1 FROM operation_ledger l
    WHERE l.record_kind = f.kind AND l.record_no = f.no AND l.action_kind = f.action
)
ORDER BY created_at, kind, no;
