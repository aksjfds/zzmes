-- 开发库已发布计划，关联重建时生成的账户、订单明细和路线主键。
INSERT INTO production_plan (
    no, order_no, status, revision, created_by, created_at, published_by, published_at
) VALUES (
    'P-3D6DA772', 'order01', 'published', 2,
    (SELECT id FROM users WHERE username = 'pmc-supervisor'),
    TIMESTAMPTZ '2026-12-16 01:56:43.657831+00',
    (SELECT id FROM users WHERE username = 'pmc-supervisor'),
    TIMESTAMPTZ '2026-12-16 01:59:05.801802+00'
);

INSERT INTO production_plan_item (
    plan_no, order_no, order_item_id, product_code, finishing_code, version, quantity
) VALUES (
    'P-3D6DA772', 'order01',
    (SELECT id FROM customer_order_item
     WHERE order_no = 'order01' AND customer_product_code = 'CHG3H88F730'),
    'Z8739', 'B', '01', 800
);

-- 按发布时的任务顺序恢复，plan_id 指向生产计划明细。
INSERT INTO operation_task (
    plan_type, plan_id, product_code, finishing_code, version, route_id, node_code,
    operation_node_code, department_code, item_kind, item_code, task_quantity
)
SELECT 'production', i.id, i.product_code, i.finishing_code, i.version,
       (SELECT id FROM product_route
        WHERE product_code = i.product_code AND finishing_code = i.finishing_code AND version = i.version),
       t.node_code, t.operation_node_code, t.department_code, t.item_kind, t.item_code, i.quantity
FROM production_plan_item i
CROSS JOIN (VALUES
    (1,  'b26674b0-cbd9-4ab2-95e9-45878d0d9699', 'OP-ST',        'stamp',     'part',     'Z8739-01'),
    (2,  '9c1c2912-ce61-4833-aed0-3dd0b3a2affa', 'OP-BUY',       'purchase',  'part',     'Z8739-02'),
    (3,  '67a7b325-f364-4fb2-b8cd-6ae6e7b008ae', 'OP-QC-IQC',    'qc',        'part',     'Z8739-01'),
    (5,  '5f0a40a1-1e91-4dce-a9fb-94ebb3a603fc', 'OP-CNC',       'machining', 'part',     'Z8739-01'),
    (6,  'd6de45ef-d949-4721-963e-ae1401c6bee8', 'OP-GRINDING',  'polishing', 'part',     'Z8739-02'),
    (7,  'd7bc532a-3745-4e64-8875-7ad87c1b3525', 'OP-NC',        'machining', 'part',     'Z8739-01'),
    (8,  'aa0b7740-c3a2-43d0-beef-1e71f87253c2', 'OP-VIBRATION', 'polishing', 'part',     'Z8739-02'),
    (9,  '14141980-71f2-49b1-86f0-6ce76ae11fbc', 'OP-QC-IPQC',   'qc',        'part',     'Z8739-01'),
    (10, '089258ca-7ba0-4c50-895b-3aa0290a8c06', 'OP-QC-OQC',    'qc',        'part',     'Z8739-02'),
    (11, '6ddde4f8-3acd-41ab-95e2-082a6658f0f9', 'OP-ASSEMBLY',  'assembly',  'assembly', 'Z8739-81'),
    (12, '5cd347e0-f3af-4721-988d-f53f61538c70', 'OP-QC-FQC',    'qc',        'assembly', 'Z8739-81'),
    (13, '14aeb504-088c-4887-a932-d0c8c0747d3e', 'OP-OUTSOURCE', 'outsource', 'assembly', 'Z8739-81'),
    (14, '12e2401e-1dbb-4fd9-8a0d-a99bce8c3b27', 'OP-QC-LINE',   'qc',        'assembly', 'Z8739-81')
) AS t(seq, node_code, operation_node_code, department_code, item_kind, item_code)
WHERE i.plan_no = 'P-3D6DA772'
ORDER BY t.seq;

WITH created AS (
    INSERT INTO process_set (scope_kind, scope_code, department_code, product_code, set_version)
    SELECT DISTINCT 'group', 'G-ASSEMBLY', 'assembly', product_code, '默认组装'
    FROM operation_task WHERE operation_node_code = 'OP-ASSEMBLY' AND process_set_id IS NULL
    RETURNING id
)
INSERT INTO process_set_member (process_set_id, process_code, unit_price, step_no, inspection_after)
SELECT id, 'P-ASSEMBLY-01', 0.00, 1, NULL FROM created;

UPDATE operation_task t SET process_set_id = s.id FROM process_set s
WHERE t.operation_node_code = 'OP-ASSEMBLY' AND t.process_set_id IS NULL
  AND s.product_code = t.product_code AND s.scope_kind = 'group'
  AND s.scope_code = 'G-ASSEMBLY' AND s.set_version = '默认组装';
