-- 开发预置账户初始密码为 1；身份和授权按新版字段重新建立。
WITH account_scopes AS (
    SELECT code AS scope_code, name, 'production'::TEXT AS role, code AS department_code FROM department
    UNION ALL
    SELECT * FROM (VALUES
        ('engineering', '工程部', 'engineer', NULL::TEXT),
        ('business', '业务部', 'business', NULL::TEXT),
        ('pmc', 'PMC', 'planner', NULL::TEXT)
    ) AS office(scope_code, name, role, department_code)
), seats AS (
    SELECT * FROM (VALUES
        ('supervisor', '主管', 'supervisor'),
        ('clerk-1', '文员1', 'clerk'),
        ('clerk-2', '文员2', 'clerk')
    ) AS seat(suffix, label, position)
), accounts AS (
    SELECT 'admin'::TEXT AS username, '系统管理员'::TEXT AS display_name, TRUE AS is_system,
           'system_admin'::TEXT AS role, NULL::TEXT AS department_code, 'administrator'::TEXT AS position
    UNION ALL
    SELECT scope.scope_code || '-' || seat.suffix, scope.name || seat.label, FALSE,
           scope.role, scope.department_code, seat.position
    FROM account_scopes scope CROSS JOIN seats seat
)
INSERT INTO users (username, display_name, is_system, role, department_code, position, password_hash)
SELECT username, display_name, is_system, role, department_code, position, 'scrypt$a0b967ad9337361d0d21400e6c213cb2$784c5468fe2e3de64b8da9c9854dfdf5511baa60848f8c1b42fd50425c34d4d8c1d9b5da7b142ac151de2f8eab9f53bf2478bfb601834b4cdcafb0cbf3842a12'
FROM accounts ORDER BY is_system DESC, username;

INSERT INTO user_operation_node (user_id, operation_node_code, department_code)
SELECT account.id, node.code, node.department_code
FROM users account JOIN product_operation_node node USING (department_code)
WHERE account.position = 'clerk';

INSERT INTO user_workshop (user_id, workshop_code, department_code)
SELECT DISTINCT account.id, shop.code, shop.department_code
FROM users account JOIN user_operation_node grant_row ON grant_row.user_id = account.id
JOIN product_operation_node node ON node.code = grant_row.operation_node_code
JOIN workshop shop ON shop.department_code = node.department_code
    AND (node.group_code IS NULL OR shop.group_code = node.group_code)
    AND (node.workshop_code IS NULL OR shop.code = node.workshop_code)
WHERE shop.enabled;
