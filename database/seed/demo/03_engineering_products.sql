-- 新版可选工程示例；版号均为草稿，不创建计划、库存或期初来源。

INSERT INTO product (code, product_name) VALUES
    ('Z8739', '三配件装配搭扣');

INSERT INTO product_version (product_code, version) VALUES
    ('Z8739', 'A'),
    ('Z8739', 'B');

INSERT INTO product_edition (product_code, version, edition, state) VALUES
    ('Z8739', 'A', '01', 'draft'),
    ('Z8739', 'A', '02', 'draft'),
    ('Z8739', 'B', '01', 'draft');

INSERT INTO product_mapping (product_code, version, customer_code, customer_product_code) VALUES
    ('Z8739', 'A', 'CUS-01', 'CEL-001'),
    ('Z8739', 'A', 'CUS-01', 'CEL-005'),
    ('Z8739', 'A', 'CUS-02', 'ABC-008'),
    ('Z8739', 'B', 'CUS-01', 'CEL-002');

INSERT INTO product_part (product_code, code, part_name) VALUES
    ('Z8739', 'Z8739-01', '主体'),
    ('Z8739', 'Z8739-02', '过桥'),
    ('Z8739', 'Z8739-03', '弹簧');

INSERT INTO product_part_bom (product_code, version, part_code, usage_quantity, remark) VALUES
    ('Z8739', 'A', 'Z8739-01', 1, NULL),
    ('Z8739', 'A', 'Z8739-02', 1, NULL),
    ('Z8739', 'A', 'Z8739-03', 2, NULL);

INSERT INTO product_assembly (product_code, version, code, assembly_name) VALUES
    ('Z8739', 'A', 'Z8739-81', '焊接组件'),
    ('Z8739', 'A', 'Z8739-82', '搭扣总成');

INSERT INTO product_assembly_bom (
    product_code, version, assembly_id, child_kind, part_code, child_assembly_id, usage_quantity
)
SELECT parent.product_code, parent.version, parent.id, input.child_kind,
       input.part_code, child.id, input.usage_quantity
FROM (VALUES
    ('Z8739-81', 'part', 'Z8739-01', NULL, 1),
    ('Z8739-81', 'part', 'Z8739-02', NULL, 1),
    ('Z8739-82', 'assembly', NULL, 'Z8739-81', 1),
    ('Z8739-82', 'part', 'Z8739-03', NULL, 2)
) AS input(assembly_code, child_kind, part_code, child_assembly_code, usage_quantity)
JOIN product_assembly parent ON parent.product_code = 'Z8739' AND parent.version = 'A'
    AND parent.code = input.assembly_code
LEFT JOIN product_assembly child ON child.product_code = parent.product_code
    AND child.version = parent.version AND child.code = input.child_assembly_code;

INSERT INTO product_material (product_code, version, item_code, item_kind)
SELECT product_code, version, product_code, 'finished' FROM product_version
UNION ALL SELECT product_code, version, part_code, 'part' FROM product_part_bom
UNION ALL SELECT product_code, version, code, 'assembly' FROM product_assembly;

INSERT INTO product_route (product_code, version, edition)
SELECT product_code, version, edition FROM product_edition;

INSERT INTO product_route_node (
    route_id, code, product_code, version, node_kind, part_code, operation_node_code, assembly_id,
    outsource_process, x, y
)
SELECT route.id, input.code, route.product_code, route.version, input.node_kind, input.part_code,
       input.operation_node_code, assembly.id, input.outsource_process, input.x, input.y
FROM (VALUES
    ('A', '01', 'N-P01', 'part', 'Z8739-01', NULL, NULL, NULL, 0, 0),
    ('A', '01', 'N-P02', 'part', 'Z8739-02', NULL, NULL, NULL, 0, 100),
    ('A', '01', 'N-P03', 'part', 'Z8739-03', NULL, NULL, NULL, 0, 200),
    ('A', '01', 'N-ST01', 'operation', NULL, 'OP-ST', NULL, NULL, 160, 0),
    ('A', '01', 'N-ST02', 'operation', NULL, 'OP-ST', NULL, NULL, 160, 100),
    ('A', '01', 'N-BUY', 'operation', NULL, 'OP-BUY', NULL, NULL, 160, 200),
    ('A', '01', 'N-ST01-QC', 'operation', NULL, 'OP-QC-IPQC', NULL, NULL, 320, 0),
    ('A', '01', 'N-ST01-IN', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 480, 0),
    ('A', '01', 'N-ST-QC', 'operation', NULL, 'OP-QC-IPQC', NULL, NULL, 320, 100),
    ('A', '01', 'N-ST-IN', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 480, 100),
    ('A', '01', 'N-BUY-QC', 'operation', NULL, 'OP-QC-IQC', NULL, NULL, 320, 200),
    ('A', '01', 'N-BUY-IN', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 480, 200),
    ('A', '01', 'N-CNC', 'operation', NULL, 'OP-CNC', NULL, NULL, 640, 100),
    ('A', '01', 'N-CNC-QC', 'operation', NULL, 'OP-QC-IPQC', NULL, NULL, 800, 100),
    ('A', '01', 'N-CNC-IN', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 960, 100),
    ('A', '01', 'N-WELD', 'operation', NULL, 'OP-LASER', 'Z8739-81', NULL, 1120, 50),
    ('A', '01', 'N-QC', 'operation', NULL, 'OP-QC-IPQC', NULL, NULL, 1280, 50),
    ('A', '01', 'N-IN', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 1440, 50),
    ('A', '01', 'N-ASSY', 'operation', NULL, 'OP-ASSEMBLY', 'Z8739-82', NULL, 1600, 100),
    ('A', '01', 'N-FIN-QC', 'operation', NULL, 'OP-QC-FQC', NULL, NULL, 1760, 100),
    ('A', '01', 'N-FIN', 'operation', NULL, 'OP-FINISHED', NULL, NULL, 1920, 100),
    ('A', '02', 'N-P02', 'part', 'Z8739-02', NULL, NULL, NULL, 0, 100),
    ('A', '02', 'N-NC', 'operation', NULL, 'OP-NC', NULL, NULL, 160, 100),
    ('A', '02', 'N-CNC', 'operation', NULL, 'OP-CNC', NULL, NULL, 320, 100),
    ('A', '02', 'N-CNC-QC', 'operation', NULL, 'OP-QC-IPQC', NULL, NULL, 480, 100),
    ('A', '02', 'N-CNC-IN', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 640, 100)
) AS input(version, edition, code, node_kind, part_code, operation_node_code, assembly_code, outsource_process, x, y)
JOIN product_route route ON route.product_code = 'Z8739' AND route.version = input.version AND route.edition = input.edition
LEFT JOIN product_assembly assembly ON assembly.product_code = route.product_code
    AND assembly.version = route.version AND assembly.code = input.assembly_code;

INSERT INTO product_route_edge (route_id, code, source_node_code, target_node_code)
SELECT route.id, input.code, input.source_node_code, input.target_node_code
FROM (VALUES
    ('A', '01', 'E-01', 'N-P01', 'N-ST01'),
    ('A', '01', 'E-02', 'N-P02', 'N-ST02'),
    ('A', '01', 'E-03', 'N-P03', 'N-BUY'),
    ('A', '01', 'E-04', 'N-ST01', 'N-ST01-QC'),
    ('A', '01', 'E-05', 'N-ST02', 'N-ST-QC'),
    ('A', '01', 'E-06', 'N-WELD', 'N-QC'),
    ('A', '01', 'E-07', 'N-QC', 'N-IN'),
    ('A', '01', 'E-08', 'N-IN', 'N-ASSY'),
    ('A', '01', 'E-09', 'N-BUY', 'N-BUY-QC'),
    ('A', '01', 'E-10', 'N-ASSY', 'N-FIN-QC'),
    ('A', '01', 'E-11', 'N-CNC', 'N-CNC-QC'),
    ('A', '01', 'E-12', 'N-ST-QC', 'N-ST-IN'),
    ('A', '01', 'E-13', 'N-ST-IN', 'N-CNC'),
    ('A', '01', 'E-14', 'N-FIN-QC', 'N-FIN'),
    ('A', '01', 'E-15', 'N-ST01-QC', 'N-ST01-IN'),
    ('A', '01', 'E-16', 'N-ST01-IN', 'N-WELD'),
    ('A', '01', 'E-17', 'N-BUY-QC', 'N-BUY-IN'),
    ('A', '01', 'E-18', 'N-BUY-IN', 'N-ASSY'),
    ('A', '01', 'E-19', 'N-CNC-QC', 'N-CNC-IN'),
    ('A', '01', 'E-20', 'N-CNC-IN', 'N-WELD'),
    ('A', '02', 'E-01', 'N-P02', 'N-NC'),
    ('A', '02', 'E-02', 'N-NC', 'N-CNC'),
    ('A', '02', 'E-03', 'N-CNC', 'N-CNC-QC'),
    ('A', '02', 'E-04', 'N-CNC-QC', 'N-CNC-IN')
) AS input(version, edition, code, source_node_code, target_node_code)
JOIN product_route route ON route.product_code = 'Z8739' AND route.version = input.version AND route.edition = input.edition;

INSERT INTO processing_route (scope_kind, scope_code, department_code, product_code, route_version) VALUES
    ('group', 'G-CNC', 'machining', 'Z8739', '02'),
    ('workshop', 'W-NC', 'machining', 'Z8739', '01'),
    ('workshop', 'W-NC', 'machining', 'Z8739', '02');

INSERT INTO processing_route_step (processing_route_id, step_no, process_code, unit_price)
SELECT route.id, input.step_no, input.process_code, input.unit_price
FROM (VALUES
    ('group', 'G-CNC', '02', 1, 'P-CNC1-01', 0.20::NUMERIC),
    ('group', 'G-CNC', '02', 2, 'P-IPQC-01', NULL::NUMERIC),
    ('group', 'G-CNC', '02', 3, 'P-CNC2-02', 0.35::NUMERIC),
    ('workshop', 'W-NC', '01', 1, 'P-NC-01', 0.20::NUMERIC),
    ('workshop', 'W-NC', '01', 2, 'P-IPQC-01', NULL::NUMERIC),
    ('workshop', 'W-NC', '02', 1, 'P-NC-01', 0.20::NUMERIC)
) AS input(scope_kind, scope_code, route_version, step_no, process_code, unit_price)
JOIN processing_route route ON route.product_code = 'Z8739' AND route.scope_kind = input.scope_kind
    AND route.scope_code = input.scope_code AND route.route_version = input.route_version
ORDER BY route.id, input.step_no;
