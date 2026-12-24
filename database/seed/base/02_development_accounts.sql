-- 开发预置账户初始密码为 1；身份和授权按新版字段重新建立。
WITH account_scopes AS (
    SELECT code AS scope_code, name, 'production'::TEXT AS role, code AS department_code FROM department
    WHERE code <> 'purchase'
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
    WHERE scope.department_code IS NULL OR (seat.position = 'supervisor' AND scope.department_code <> 'polishing')
)
INSERT INTO users (username, display_name, is_system, role, department_code, position, password_hash)
SELECT username, display_name, is_system, role, department_code, position, 'scrypt$a0b967ad9337361d0d21400e6c213cb2$784c5468fe2e3de64b8da9c9854dfdf5511baa60848f8c1b42fd50425c34d4d8c1d9b5da7b142ac151de2f8eab9f53bf2478bfb601834b4cdcafb0cbf3842a12'
FROM accounts ORDER BY is_system DESC, username;

INSERT INTO users (username, display_name, role, department_code, position, password_hash,
                   clerk_scope, clerk_group_code, clerk_workshop_code)
SELECT label.login, label.title, 'production', n.department_code, 'supervisor', 'scrypt$a0b967ad9337361d0d21400e6c213cb2$784c5468fe2e3de64b8da9c9854dfdf5511baa60848f8c1b42fd50425c34d4d8c1d9b5da7b142ac151de2f8eab9f53bf2478bfb601834b4cdcafb0cbf3842a12',
       CASE WHEN n.group_code IS NOT NULL THEN 'group' ELSE 'workshop' END, n.group_code, n.workshop_code
FROM (VALUES
    ('OP-GRINDING', 'polishing-grinding-supervisor', '打磨组主管'),
    ('OP-VIBRATION', 'polishing-vibration-supervisor', '振机车间主管')
) AS label(node_code, login, title)
JOIN product_operation_node n ON n.code = label.node_code AND n.department_code = 'polishing'
ORDER BY label.login;

-- 每种归属只选一个代表工序。仓库部两种入库工序共用部门文员。
WITH clerks AS (
SELECT n.department_code,
       label.login || CASE WHEN n.group_code IS NULL THEN '' ELSE '-' || seat END AS username,
       label.title || CASE WHEN n.group_code IS NULL THEN '' ELSE seat::text END AS display_name,
       CASE WHEN n.group_code IS NOT NULL THEN 'group'
            WHEN n.workshop_code IS NOT NULL THEN 'workshop' ELSE 'department' END AS clerk_scope,
       n.group_code AS clerk_group_code, n.workshop_code AS clerk_workshop_code
FROM (VALUES
    ('OP-ST', 'stamp-clerk', '冲压部文员'),
    ('OP-CNC', 'machining-cnc', 'CNC组文员'),
    ('OP-NC', 'machining-nc', 'NC车间文员'),
    ('OP-DRILL', 'machining-drill', '钻床车间文员'),
    ('OP-GRINDING', 'polishing-grinding', '打磨组文员'),
    ('OP-VIBRATION', 'polishing-vibration', '振机车间文员'),
    ('OP-ASSEMBLY', 'assembly-group', '装配组文员'),
    ('OP-LASER', 'assembly-weld', '焊接车间文员'),
    ('OP-QC-IQC', 'qc-iqc', 'IQC文员'),
    ('OP-QC-IPQC', 'qc-ipqc', 'IPQC文员'),
    ('OP-QC-FQC', 'qc-fqc', 'FQC文员'),
    ('OP-QC-OQC', 'qc-oqc', 'OQC文员'),
    ('OP-QC-LINE', 'qc-line', '线检文员'),
    ('OP-OUTSOURCE', 'outsource-clerk', '委外部文员'),
    ('OP-WAREHOUSE', 'warehouse-clerk', '仓库部文员')
) AS label(node_code, login, title)
JOIN product_operation_node n ON n.code = label.node_code
CROSS JOIN LATERAL generate_series(1, CASE WHEN n.group_code IS NULL THEN 1 ELSE 2 END) AS slots(seat)
)
INSERT INTO users (username, display_name, role, department_code, position, password_hash,
                   clerk_scope, clerk_group_code, clerk_workshop_code)
SELECT username, display_name, 'production', department_code, 'clerk', 'scrypt$a0b967ad9337361d0d21400e6c213cb2$784c5468fe2e3de64b8da9c9854dfdf5511baa60848f8c1b42fd50425c34d4d8c1d9b5da7b142ac151de2f8eab9f53bf2478bfb601834b4cdcafb0cbf3842a12',
       clerk_scope, clerk_group_code, clerk_workshop_code
FROM clerks ORDER BY username;

-- 冲压部预置账户关闭工艺路线和返修派工，保留普通派工、回料接收和复检。
UPDATE users
SET permissions = concat_ws(',',
    'department:work-order:view', 'material:view', 'stock:view', 'ledger:view',
    'stamp:input', 'stamp:output', 'grinding:assign', 'grinding:assignment-issue',
    'material-request:view', 'material-request:create',
    'handoff:view', 'handoff:history', 'handoff:create', 'return:receive', 'handoff:receive',
    'repair:return', 'repair:result', 'stamp:reinspect',
    'grinding:result', 'grinding:main-inspection', 'material:freeze-transfer', 'material:document',
    'handoff:cancel', 'handoff:move-receive', 'handoff:scrap-in', 'ledger:reverse',
    'grinding:workers:view', 'grinding:processes:view',
    CASE WHEN position = 'supervisor' THEN 'grinding:workers:add' END,
    CASE WHEN position = 'supervisor' THEN 'grinding:processes:add' END,
    'assignment-report:view',
    CASE WHEN position = 'supervisor' THEN 'assignment-report:export' END,
    CASE WHEN position = 'supervisor' THEN 'grinding:workers:manage' END,
    CASE WHEN position = 'supervisor' THEN 'grinding:processes:manage' END,
    'document:print', 'department-report:view',
    CASE WHEN position = 'supervisor' THEN 'department-report:export' END
)
WHERE department_code = 'stamp' AND username IN ('stamp-supervisor', 'stamp-clerk');
