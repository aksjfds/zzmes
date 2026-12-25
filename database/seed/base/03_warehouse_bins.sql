INSERT INTO warehouse_bin (code, name, department_code) VALUES
    ('WH-01', '胚料仓', 'warehouse'),
    ('WH-02', '机加中转仓', 'warehouse'),
    ('WH-03', '半成品仓', 'warehouse'),
    ('WH-04', '成品仓1', 'warehouse'),
    ('WH-05', '成品仓2', 'warehouse'),
    ('WH-06', '报废仓', 'warehouse'),
    ('WH-08', '辅料仓', 'warehouse'),
    ('WH-09', '外购件仓', 'warehouse');

INSERT INTO user_scope (user_id, scope_type, scope_code)
SELECT u.id, 'warehouse', b.code
FROM users u JOIN warehouse_bin b ON b.department_code = u.department_code
WHERE u.department_code = 'warehouse';
