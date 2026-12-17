-- Z8739 B/01 工程快照。重建时由数据库分配装配体、路线和步骤关联所用的内部 ID。

INSERT INTO product (code, product_name, revision, created_at, updated_at) VALUES
    ('Z8739', '三配件装配搭扣', 6, '2026-12-15 06:47:21.554402+00', '2026-12-15 07:02:23.496058+00');

INSERT INTO product_version (product_code, version) VALUES
    ('Z8739', 'B');

INSERT INTO product_edition (product_code, version, edition, state) VALUES
    ('Z8739', 'B', '01', 'published');

INSERT INTO product_mapping (product_code, version, customer_code, customer_product_code) VALUES
    ('Z8739', 'B', 'CUS-01', 'CHG3H88F730');

INSERT INTO product_part (product_code, code, part_name) VALUES
    ('Z8739', 'Z8739-01', '主体'),
    ('Z8739', 'Z8739-02', '过桥');

INSERT INTO product_part_bom (product_code, version, part_code, usage_quantity, remark) VALUES
    ('Z8739', 'B', 'Z8739-01', 1, NULL),
    ('Z8739', 'B', 'Z8739-02', 1, NULL);

INSERT INTO product_assembly (product_code, version, code, assembly_name) VALUES
    ('Z8739', 'B', 'Z8739-81', '（主体+过桥）装配体');

INSERT INTO product_assembly_bom (product_code, version, assembly_id, child_kind, part_code, usage_quantity)
SELECT a.product_code, a.version, a.id, 'part', p.part_code, p.usage_quantity
FROM product_assembly a
JOIN product_part_bom p ON p.product_code = a.product_code AND p.version = a.version
WHERE a.product_code = 'Z8739' AND a.version = 'B' AND a.code = 'Z8739-81'
    AND p.part_code IN ('Z8739-01', 'Z8739-02')
ORDER BY p.part_code;

INSERT INTO product_material (product_code, version, item_code, item_kind) VALUES
    ('Z8739', 'B', 'Z8739', 'finished'),
    ('Z8739', 'B', 'Z8739-01', 'part'),
    ('Z8739', 'B', 'Z8739-02', 'part'),
    ('Z8739', 'B', 'Z8739-81', 'assembly');

INSERT INTO product_route (product_code, version, edition) VALUES
    ('Z8739', 'B', '01');

INSERT INTO product_route_node (
    route_id, code, product_code, version, node_kind, part_code, operation_node_code,
    assembly_id, outsource_process, x, y, display
)
SELECT r.id, n.code, r.product_code, r.version, n.node_kind, n.part_code, n.operation_node_code,
       a.id, n.outsource_process, n.x, n.y, n.display
FROM product_route r
CROSS JOIN (VALUES
    ('5073cbcc-6b4c-4769-84e6-937ee6d10646', 'part', 'Z8739-01', NULL, NULL, NULL, 120, 150, '{"label": "Z8739-01 · 主体", "label_position": {"x": 120.0, "y": 150.0}}'::jsonb),
    ('b26674b0-cbd9-4ab2-95e9-45878d0d9699', 'operation', NULL, 'OP-ST', NULL, NULL, 250, 150, '{"label": "冲压", "label_position": {"x": 250.0, "y": 150.0}}'::jsonb),
    ('67a7b325-f364-4fb2-b8cd-6ae6e7b008ae', 'operation', NULL, 'OP-QC-IQC', NULL, NULL, 380, 150, '{"label": "IQC", "label_position": {"x": 380.0, "y": 150.0}}'::jsonb),
    ('9e500de6-cd45-4b23-b051-fc84686b2841', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 510, 150, '{"label": "入库", "label_position": {"x": 510.0, "y": 150.0}}'::jsonb),
    ('5f0a40a1-1e91-4dce-a9fb-94ebb3a603fc', 'operation', NULL, 'OP-CNC', NULL, NULL, 640, 150, '{"label": "CNC", "label_position": {"x": 640.0, "y": 150.0}}'::jsonb),
    ('d7bc532a-3745-4e64-8875-7ad87c1b3525', 'operation', NULL, 'OP-NC', NULL, NULL, 770, 150, '{"label": "NC", "label_position": {"x": 770.0, "y": 150.0}}'::jsonb),
    ('14141980-71f2-49b1-86f0-6ce76ae11fbc', 'operation', NULL, 'OP-QC-IPQC', NULL, NULL, 900, 150, '{"label": "IPQC", "label_position": {"x": 900.0, "y": 150.0}}'::jsonb),
    ('042d3f02-6eaf-4bf3-b06a-117be2918390', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 1040, 150, '{"label": "入库", "label_position": {"x": 1040.0, "y": 150.0}}'::jsonb),
    ('ecaefc53-5e2a-44ba-a636-0c77cae1cd6e', 'part', 'Z8739-02', NULL, NULL, NULL, 120, 230, '{"label": "Z8739-02 · 过桥", "label_position": {"x": 120.0, "y": 230.0}}'::jsonb),
    ('9c1c2912-ce61-4833-aed0-3dd0b3a2affa', 'operation', NULL, 'OP-BUY', NULL, NULL, 250, 230, '{"label": "外购", "label_position": {"x": 250.0, "y": 230.0}}'::jsonb),
    ('b5019678-81a5-4472-9254-a09d68c1aaf8', 'operation', NULL, 'OP-QC-FQC', NULL, NULL, 380, 230, '{"label": "FQC", "label_position": {"x": 380.0, "y": 230.0}}'::jsonb),
    ('f3b3794f-3015-414e-85ad-d6a55fb7f605', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 510, 230, '{"label": "入库", "label_position": {"x": 510.0, "y": 230.0}}'::jsonb),
    ('d6de45ef-d949-4721-963e-ae1401c6bee8', 'operation', NULL, 'OP-GRINDING', NULL, NULL, 640, 230, '{"label": "打磨", "label_position": {"x": 640.0, "y": 230.0}}'::jsonb),
    ('aa0b7740-c3a2-43d0-beef-1e71f87253c2', 'operation', NULL, 'OP-VIBRATION', NULL, NULL, 770, 230, '{"label": "振机", "label_position": {"x": 770.0, "y": 230.0}}'::jsonb),
    ('089258ca-7ba0-4c50-895b-3aa0290a8c06', 'operation', NULL, 'OP-QC-OQC', NULL, NULL, 900, 230, '{"label": "OQC", "label_position": {"x": 900.0, "y": 230.0}}'::jsonb),
    ('fb9991a4-8558-44e9-b0a1-4e75b21b0fbf', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 1030, 230, '{"label": "入库", "label_position": {"x": 1030.0, "y": 230.0}}'::jsonb),
    ('6ddde4f8-3acd-41ab-95e2-082a6658f0f9', 'operation', NULL, 'OP-ASSEMBLY', 'Z8739-81', NULL, 1160, 230, '{"label": "装配", "label_position": {"x": 1160.0, "y": 230.0}}'::jsonb),
    ('5cd347e0-f3af-4721-988d-f53f61538c70', 'operation', NULL, 'OP-QC-FQC', NULL, NULL, 1160, 310, '{"label": "FQC", "label_position": {"x": 1160.0, "y": 310.0}}'::jsonb),
    ('1e731f98-9286-4991-84a4-9eac3944ad58', 'operation', NULL, 'OP-WAREHOUSE', NULL, NULL, 1160, 390, '{"label": "入库", "label_position": {"x": 1160.0, "y": 390.0}}'::jsonb),
    ('14aeb504-088c-4887-a932-d0c8c0747d3e', 'operation', NULL, 'OP-OUTSOURCE', NULL, 'plating', 1160, 470, '{"label": "外发电镀", "label_position": {"x": 1160.0, "y": 470.0}}'::jsonb),
    ('12e2401e-1dbb-4fd9-8a0d-a99bce8c3b27', 'operation', NULL, 'OP-QC-LINE', NULL, NULL, 1160, 550, '{"label": "线检", "label_position": {"x": 1160.0, "y": 550.0}}'::jsonb),
    ('8ca16c20-c478-4894-b4b1-6fb47fef5a9b', 'operation', NULL, 'OP-FINISHED', NULL, NULL, 1160, 630, '{"label": "成品入库", "label_position": {"x": 1160.0, "y": 630.0}}'::jsonb)
) AS n(code, node_kind, part_code, operation_node_code, assembly_code, outsource_process, x, y, display)
LEFT JOIN product_assembly a ON a.product_code = r.product_code AND a.version = r.version AND a.code = n.assembly_code
WHERE r.product_code = 'Z8739' AND r.version = 'B' AND r.edition = '01';

INSERT INTO product_route_edge (route_id, code, source_node_code, target_node_code, display)
SELECT r.id, e.code, e.source_node_code, e.target_node_code, e.display
FROM product_route r
CROSS JOIN (VALUES
    ('f981349b-3b2e-46df-8f35-f612acc40072', '5073cbcc-6b4c-4769-84e6-937ee6d10646', 'b26674b0-cbd9-4ab2-95e9-45878d0d9699', '{"points": [{"x": 164.0, "y": 150.0}, {"x": 206.0, "y": 150.0}], "end_point": {"x": 206.0, "y": 150.0}, "start_point": {"x": 164.0, "y": 150.0}, "source_anchor_id": "5073cbcc-6b4c-4769-84e6-937ee6d10646_1", "target_anchor_id": "b26674b0-cbd9-4ab2-95e9-45878d0d9699_3"}'::jsonb),
    ('77a55bc7-022a-495a-83bd-49871ba6d0d3', 'b26674b0-cbd9-4ab2-95e9-45878d0d9699', '67a7b325-f364-4fb2-b8cd-6ae6e7b008ae', '{"points": [{"x": 294.0, "y": 150.0}, {"x": 337.5, "y": 150.0}], "end_point": {"x": 337.5, "y": 150.0}, "start_point": {"x": 294.0, "y": 150.0}, "source_anchor_id": "b26674b0-cbd9-4ab2-95e9-45878d0d9699_1", "target_anchor_id": "67a7b325-f364-4fb2-b8cd-6ae6e7b008ae_3"}'::jsonb),
    ('2ae0591c-66f7-4f34-a5dc-8d51ef7c641f', '67a7b325-f364-4fb2-b8cd-6ae6e7b008ae', '9e500de6-cd45-4b23-b051-fc84686b2841', '{"points": [{"x": 422.5, "y": 150.0}, {"x": 466.0, "y": 150.0}], "end_point": {"x": 466.0, "y": 150.0}, "start_point": {"x": 422.5, "y": 150.0}, "source_anchor_id": "67a7b325-f364-4fb2-b8cd-6ae6e7b008ae_1", "target_anchor_id": "9e500de6-cd45-4b23-b051-fc84686b2841_3"}'::jsonb),
    ('e8f06378-2b14-4420-aa1d-ad86ef576853', '9e500de6-cd45-4b23-b051-fc84686b2841', '5f0a40a1-1e91-4dce-a9fb-94ebb3a603fc', '{"points": [{"x": 554.0, "y": 150.0}, {"x": 595.0, "y": 150.0}], "end_point": {"x": 595.0, "y": 150.0}, "start_point": {"x": 554.0, "y": 150.0}, "source_anchor_id": "9e500de6-cd45-4b23-b051-fc84686b2841_1", "target_anchor_id": "5f0a40a1-1e91-4dce-a9fb-94ebb3a603fc_3"}'::jsonb),
    ('5df33f8d-91ef-4a8c-9cb9-34ac5b129554', '5f0a40a1-1e91-4dce-a9fb-94ebb3a603fc', 'd7bc532a-3745-4e64-8875-7ad87c1b3525', '{"points": [{"x": 685.0, "y": 150.0}, {"x": 730.0, "y": 150.0}], "end_point": {"x": 730.0, "y": 150.0}, "start_point": {"x": 685.0, "y": 150.0}, "source_anchor_id": "5f0a40a1-1e91-4dce-a9fb-94ebb3a603fc_1", "target_anchor_id": "d7bc532a-3745-4e64-8875-7ad87c1b3525_3"}'::jsonb),
    ('2b2cef5e-f332-493e-b0de-a2330242695c', 'd7bc532a-3745-4e64-8875-7ad87c1b3525', '14141980-71f2-49b1-86f0-6ce76ae11fbc', '{"points": [{"x": 810.0, "y": 150.0}, {"x": 853.0, "y": 150.0}], "end_point": {"x": 853.0, "y": 150.0}, "start_point": {"x": 810.0, "y": 150.0}, "source_anchor_id": "d7bc532a-3745-4e64-8875-7ad87c1b3525_1", "target_anchor_id": "14141980-71f2-49b1-86f0-6ce76ae11fbc_3"}'::jsonb),
    ('06cb375b-3531-43c9-8c6b-2dcc3ff23e38', '14141980-71f2-49b1-86f0-6ce76ae11fbc', '042d3f02-6eaf-4bf3-b06a-117be2918390', '{"points": [{"x": 947.0, "y": 150.0}, {"x": 996.0, "y": 150.0}], "end_point": {"x": 996.0, "y": 150.0}, "start_point": {"x": 947.0, "y": 150.0}, "source_anchor_id": "14141980-71f2-49b1-86f0-6ce76ae11fbc_1", "target_anchor_id": "042d3f02-6eaf-4bf3-b06a-117be2918390_3"}'::jsonb),
    ('ac91a200-84ed-4827-9ef8-57320b8262ee', '042d3f02-6eaf-4bf3-b06a-117be2918390', '6ddde4f8-3acd-41ab-95e2-082a6658f0f9', '{"points": [{"x": 1084.0, "y": 150.0}, {"x": 1160.0, "y": 150.0}, {"x": 1160.0, "y": 212.5}], "end_point": {"x": 1160.0, "y": 212.5}, "start_point": {"x": 1084.0, "y": 150.0}, "source_anchor_id": "042d3f02-6eaf-4bf3-b06a-117be2918390_1", "target_anchor_id": "6ddde4f8-3acd-41ab-95e2-082a6658f0f9_0"}'::jsonb),
    ('f078c9d2-03f2-4e2d-b87b-e40882120cd8', 'ecaefc53-5e2a-44ba-a636-0c77cae1cd6e', '9c1c2912-ce61-4833-aed0-3dd0b3a2affa', '{"points": [{"x": 164.0, "y": 230.0}, {"x": 206.0, "y": 230.0}], "end_point": {"x": 206.0, "y": 230.0}, "start_point": {"x": 164.0, "y": 230.0}, "source_anchor_id": "ecaefc53-5e2a-44ba-a636-0c77cae1cd6e_1", "target_anchor_id": "9c1c2912-ce61-4833-aed0-3dd0b3a2affa_3"}'::jsonb),
    ('1406a2fd-3327-4092-b242-4da88a10fcc0', '9c1c2912-ce61-4833-aed0-3dd0b3a2affa', 'b5019678-81a5-4472-9254-a09d68c1aaf8', '{"points": [{"x": 294.0, "y": 230.0}, {"x": 335.0, "y": 230.0}], "end_point": {"x": 335.0, "y": 230.0}, "start_point": {"x": 294.0, "y": 230.0}, "source_anchor_id": "9c1c2912-ce61-4833-aed0-3dd0b3a2affa_1", "target_anchor_id": "b5019678-81a5-4472-9254-a09d68c1aaf8_3"}'::jsonb),
    ('94d40c22-7e1b-4bf8-a20d-3156516a9462', 'b5019678-81a5-4472-9254-a09d68c1aaf8', 'f3b3794f-3015-414e-85ad-d6a55fb7f605', '{"points": [{"x": 425.0, "y": 230.0}, {"x": 466.0, "y": 230.0}], "end_point": {"x": 466.0, "y": 230.0}, "start_point": {"x": 425.0, "y": 230.0}, "source_anchor_id": "b5019678-81a5-4472-9254-a09d68c1aaf8_1", "target_anchor_id": "f3b3794f-3015-414e-85ad-d6a55fb7f605_3"}'::jsonb),
    ('e8ceaad4-707b-4152-874c-b2fd903cd3c3', 'f3b3794f-3015-414e-85ad-d6a55fb7f605', 'd6de45ef-d949-4721-963e-ae1401c6bee8', '{"points": [{"x": 554.0, "y": 230.0}, {"x": 596.0, "y": 230.0}], "end_point": {"x": 596.0, "y": 230.0}, "start_point": {"x": 554.0, "y": 230.0}, "source_anchor_id": "f3b3794f-3015-414e-85ad-d6a55fb7f605_1", "target_anchor_id": "d6de45ef-d949-4721-963e-ae1401c6bee8_3"}'::jsonb),
    ('1f14c0c8-5641-430c-b793-e534f2540f1f', 'd6de45ef-d949-4721-963e-ae1401c6bee8', 'aa0b7740-c3a2-43d0-beef-1e71f87253c2', '{"points": [{"x": 684.0, "y": 230.0}, {"x": 726.0, "y": 230.0}], "end_point": {"x": 726.0, "y": 230.0}, "start_point": {"x": 684.0, "y": 230.0}, "source_anchor_id": "d6de45ef-d949-4721-963e-ae1401c6bee8_1", "target_anchor_id": "aa0b7740-c3a2-43d0-beef-1e71f87253c2_3"}'::jsonb),
    ('364b5039-07a1-4d3e-ae0d-ad57eb131c93', 'aa0b7740-c3a2-43d0-beef-1e71f87253c2', '089258ca-7ba0-4c50-895b-3aa0290a8c06', '{"points": [{"x": 814.0, "y": 230.0}, {"x": 854.0, "y": 230.0}], "end_point": {"x": 854.0, "y": 230.0}, "start_point": {"x": 814.0, "y": 230.0}, "source_anchor_id": "aa0b7740-c3a2-43d0-beef-1e71f87253c2_1", "target_anchor_id": "089258ca-7ba0-4c50-895b-3aa0290a8c06_3"}'::jsonb),
    ('45af2217-ca52-4555-805b-eedbfc4f88dc', '089258ca-7ba0-4c50-895b-3aa0290a8c06', 'fb9991a4-8558-44e9-b0a1-4e75b21b0fbf', '{"points": [{"x": 946.0, "y": 230.0}, {"x": 986.0, "y": 230.0}], "end_point": {"x": 986.0, "y": 230.0}, "start_point": {"x": 946.0, "y": 230.0}, "source_anchor_id": "089258ca-7ba0-4c50-895b-3aa0290a8c06_1", "target_anchor_id": "fb9991a4-8558-44e9-b0a1-4e75b21b0fbf_3"}'::jsonb),
    ('8d4c60a5-0591-40f9-b77b-f6ee8f424e6a', 'fb9991a4-8558-44e9-b0a1-4e75b21b0fbf', '6ddde4f8-3acd-41ab-95e2-082a6658f0f9', '{"points": [{"x": 1074.0, "y": 230.0}, {"x": 1116.0, "y": 230.0}], "end_point": {"x": 1116.0, "y": 230.0}, "start_point": {"x": 1074.0, "y": 230.0}, "source_anchor_id": "fb9991a4-8558-44e9-b0a1-4e75b21b0fbf_1", "target_anchor_id": "6ddde4f8-3acd-41ab-95e2-082a6658f0f9_3"}'::jsonb),
    ('f0abf0d1-e4c5-48d8-87a0-d96f39b9e099', '6ddde4f8-3acd-41ab-95e2-082a6658f0f9', '5cd347e0-f3af-4721-988d-f53f61538c70', '{"points": [{"x": 1160.0, "y": 247.5}, {"x": 1160.0, "y": 292.5}], "end_point": {"x": 1160.0, "y": 292.5}, "start_point": {"x": 1160.0, "y": 247.5}, "source_anchor_id": "6ddde4f8-3acd-41ab-95e2-082a6658f0f9_2", "target_anchor_id": "5cd347e0-f3af-4721-988d-f53f61538c70_0"}'::jsonb),
    ('fe46f9af-75d1-4fec-802a-a5aaf244fce7', '5cd347e0-f3af-4721-988d-f53f61538c70', '1e731f98-9286-4991-84a4-9eac3944ad58', '{"points": [{"x": 1160.0, "y": 327.5}, {"x": 1160.0, "y": 372.5}], "end_point": {"x": 1160.0, "y": 372.5}, "start_point": {"x": 1160.0, "y": 327.5}, "source_anchor_id": "5cd347e0-f3af-4721-988d-f53f61538c70_2", "target_anchor_id": "1e731f98-9286-4991-84a4-9eac3944ad58_0"}'::jsonb),
    ('8c07d707-2fd4-4055-ab84-e777e6397e3a', '1e731f98-9286-4991-84a4-9eac3944ad58', '14aeb504-088c-4887-a932-d0c8c0747d3e', '{"points": [{"x": 1160.0, "y": 407.5}, {"x": 1160.0, "y": 452.5}], "end_point": {"x": 1160.0, "y": 452.5}, "start_point": {"x": 1160.0, "y": 407.5}, "source_anchor_id": "1e731f98-9286-4991-84a4-9eac3944ad58_2", "target_anchor_id": "14aeb504-088c-4887-a932-d0c8c0747d3e_0"}'::jsonb),
    ('f5e7606c-9af7-4de2-8213-5cb9f2097d50', '14aeb504-088c-4887-a932-d0c8c0747d3e', '12e2401e-1dbb-4fd9-8a0d-a99bce8c3b27', '{"points": [{"x": 1160.0, "y": 487.5}, {"x": 1160.0, "y": 532.5}], "end_point": {"x": 1160.0, "y": 532.5}, "start_point": {"x": 1160.0, "y": 487.5}, "source_anchor_id": "14aeb504-088c-4887-a932-d0c8c0747d3e_2", "target_anchor_id": "12e2401e-1dbb-4fd9-8a0d-a99bce8c3b27_0"}'::jsonb),
    ('d486cb1c-d7af-4a12-9cab-ec363ffe452b', '12e2401e-1dbb-4fd9-8a0d-a99bce8c3b27', '8ca16c20-c478-4894-b4b1-6fb47fef5a9b', '{"points": [{"x": 1160.0, "y": 567.5}, {"x": 1160.0, "y": 612.5}], "end_point": {"x": 1160.0, "y": 612.5}, "start_point": {"x": 1160.0, "y": 567.5}, "source_anchor_id": "12e2401e-1dbb-4fd9-8a0d-a99bce8c3b27_2", "target_anchor_id": "8ca16c20-c478-4894-b4b1-6fb47fef5a9b_0"}'::jsonb)
) AS e(code, source_node_code, target_node_code, display)
WHERE r.product_code = 'Z8739' AND r.version = 'B' AND r.edition = '01';

INSERT INTO process_set (scope_kind, scope_code, department_code, product_code, set_version) VALUES
    ('group', 'G-CNC', 'machining', 'Z8739', '02');

INSERT INTO process_set_member (process_set_id, process_code, unit_price)
SELECT route.id, input.process_code, input.unit_price
FROM (VALUES
    ('group', 'G-CNC', '02', 'P-CNC1-01', 0.20::NUMERIC),
    ('group', 'G-CNC', '02', 'P-CNC2-02', 0.35::NUMERIC)
) AS input(scope_kind, scope_code, set_version, process_code, unit_price)
JOIN process_set route ON route.product_code = 'Z8739' AND route.scope_kind = input.scope_kind
    AND route.scope_code = input.scope_code AND route.set_version = input.set_version;
