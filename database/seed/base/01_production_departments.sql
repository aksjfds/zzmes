-- 新版组织和具体工序定义；不导入旧库档案或旧执行目标。

INSERT INTO department (code, name) VALUES
    ('stamp', '冲压部'),
    ('machining', '机加部'),
    ('polishing', '表面处理部'),
    ('assembly', '组装部'),
    ('qc', '品质部'),
    ('outsource', '委外部'),
    ('purchase', '外购部'),
    ('warehouse', '仓库部');

INSERT INTO "group" (code, name, department_code) VALUES
    ('G-CNC', 'CNC 组', 'machining'),
    ('G-GRINDING', '打磨组', 'polishing'),
    ('G-ASSEMBLY', '装配组', 'assembly');

INSERT INTO workshop (code, name, department_code, group_code) VALUES
    ('W-CNC1', 'CNC1', 'machining', 'G-CNC'),
    ('W-CNC2', 'CNC2', 'machining', 'G-CNC'),
    ('W-NC', 'NC', 'machining', NULL),
    ('W-DRILL', '钻床', 'machining', NULL),
    ('W-FORGE', '锻压', 'stamp', NULL),
    ('W-POLISHING1', '抛光1', 'polishing', 'G-GRINDING'),
    ('W-POLISHING2', '抛光2', 'polishing', 'G-GRINDING'),
    ('W-SANDING', '砂机', 'polishing', 'G-GRINDING'),
    ('W-AUTO-SURFACE-GRINDING', '自动平磨', 'polishing', 'G-GRINDING'),
    ('W-SURFACE-LAPPING', '平面研磨', 'polishing', 'G-GRINDING'),
    ('W-FINISHING', '清光', 'polishing', 'G-GRINDING'),
    ('W-VIBRATION', '振机', 'polishing', NULL),
    ('W-WELD', '焊接', 'assembly', NULL),
    ('W-ASSEMBLY1', '组装1', 'assembly', 'G-ASSEMBLY'),
    ('W-ASSEMBLY2', '组装2', 'assembly', 'G-ASSEMBLY'),
    ('W-ASSEMBLY3', '组装3', 'assembly', 'G-ASSEMBLY'),
    ('W-IQC', 'IQC', 'qc', NULL),
    ('W-IPQC', 'IPQC', 'qc', NULL),
    ('W-FQC', 'FQC', 'qc', NULL),
    ('W-OQC', 'OQC', 'qc', NULL),
    ('W-LINE', '线检', 'qc', NULL);

INSERT INTO product_operation_node (code, name, department_code, group_code, workshop_code) VALUES
    ('OP-ST', '冲压', 'stamp', NULL, NULL),
    ('OP-NC', 'NC', 'machining', NULL, 'W-NC'),
    ('OP-DRILL', '钻床', 'machining', NULL, 'W-DRILL'),
    ('OP-CNC', 'CNC', 'machining', 'G-CNC', NULL),
    ('OP-GRINDING', '打磨', 'polishing', 'G-GRINDING', NULL),
    ('OP-VIBRATION', '振机', 'polishing', NULL, 'W-VIBRATION'),
    ('OP-LASER', '焊接', 'assembly', NULL, 'W-WELD'),
    ('OP-ASSEMBLY', '装配', 'assembly', 'G-ASSEMBLY', NULL),
    ('OP-OUTSOURCE', '外发', 'outsource', NULL, NULL),
    ('OP-BUY', '外购入库', 'purchase', NULL, NULL),
    ('OP-WAREHOUSE', '入库', 'warehouse', NULL, NULL),
    ('OP-QC-IQC', 'IQC', 'qc', NULL, 'W-IQC'),
    ('OP-QC-IPQC', 'IPQC', 'qc', NULL, 'W-IPQC'),
    ('OP-QC-FQC', 'FQC', 'qc', NULL, 'W-FQC'),
    ('OP-QC-OQC', 'OQC', 'qc', NULL, 'W-OQC'),
    ('OP-QC-LINE', '线检', 'qc', NULL, 'W-LINE'),
    ('OP-FINISHED', '成品入库', 'warehouse', NULL, NULL);

-- 装配任务默认路线所需的共享工艺。
INSERT INTO process (code, name, department_code, group_code) VALUES
    ('P-ASSEMBLY-01', '组装', 'assembly', 'G-ASSEMBLY');
