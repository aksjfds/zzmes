-- 编码与工程路线节点的 outsource_process 一致，委外部所有加工商共用。
INSERT INTO process (code, name, department_code, workshop_code) VALUES
    ('etching', '外发蚀字', 'outsource', NULL),
    ('oil_filling', '外发填油', 'outsource', NULL),
    ('plating', '外发电镀', 'outsource', NULL),
    ('polishing', '外发抛光', 'outsource', NULL),
    ('cnc', '外发CNC', 'outsource', NULL),
    ('resin_dropping', '外发滴胶', 'outsource', NULL),
    ('rubber_coating', '外发包胶', 'outsource', NULL);
