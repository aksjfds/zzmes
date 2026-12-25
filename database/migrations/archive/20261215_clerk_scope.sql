-- 仅用于旧版标准开发账户。整个文件必须作为单个事务执行。
SET LOCAL lock_timeout = '5s';
LOCK TABLE users, user_sessions, user_operation_node, user_workshop IN ACCESS EXCLUSIVE MODE;
LOCK TABLE product_operation_node, workshop IN SHARE MODE;

CREATE TEMP TABLE clerk_migration ON COMMIT DROP AS
SELECT n.department_code,
       label.login || CASE WHEN n.group_code IS NULL THEN '' ELSE '-' || seat END AS username,
       label.title || CASE WHEN n.group_code IS NULL THEN '' ELSE seat::text END AS display_name,
       CASE WHEN n.group_code IS NOT NULL THEN 'group'
            WHEN n.workshop_code IS NOT NULL THEN 'workshop' ELSE 'department' END AS clerk_scope,
       n.group_code AS clerk_group_code, n.workshop_code AS clerk_workshop_code,
       n.department_code || '-clerk-' || (label.previous_seat + seat - 1) AS previous_login
FROM (VALUES
    ('OP-ST', 'stamp-clerk', '冲压部文员', 1),
    ('OP-CNC', 'machining-cnc', 'CNC组文员', 1),
    ('OP-NC', 'machining-nc', 'NC车间文员', NULL),
    ('OP-DRILL', 'machining-drill', '钻床车间文员', NULL),
    ('OP-GRINDING', 'polishing-grinding', '打磨组文员', 1),
    ('OP-VIBRATION', 'polishing-vibration', '振机车间文员', NULL),
    ('OP-ASSEMBLY', 'assembly-group', '装配组文员', 1),
    ('OP-LASER', 'assembly-weld', '焊接车间文员', NULL),
    ('OP-QC-IQC', 'qc-iqc', 'IQC文员', 1),
    ('OP-QC-IPQC', 'qc-ipqc', 'IPQC文员', 2),
    ('OP-QC-FQC', 'qc-fqc', 'FQC文员', NULL),
    ('OP-QC-OQC', 'qc-oqc', 'OQC文员', NULL),
    ('OP-QC-LINE', 'qc-line', '线检文员', NULL),
    ('OP-OUTSOURCE', 'outsource-clerk', '委外部文员', 1),
    ('OP-BUY', 'purchase-clerk', '外购部文员', 1),
    ('OP-WAREHOUSE', 'warehouse-clerk', '仓库部文员', 1)
) AS label(node_code, login, title, previous_seat)
JOIN product_operation_node n ON n.code = label.node_code
CROSS JOIN LATERAL generate_series(1, CASE WHEN n.group_code IS NULL THEN 1 ELSE 2 END) AS slots(seat);

DO $guard$
BEGIN
    IF (SELECT count(*) FROM clerk_migration) <> 19
       OR (SELECT count(*) FROM users WHERE role = 'production' AND position = 'clerk') <> 16
       OR EXISTS (
           SELECT 1 FROM users u WHERE u.role = 'production' AND u.position = 'clerk'
             AND (u.username NOT IN (u.department_code || '-clerk-1', u.department_code || '-clerk-2')
                  OR u.revision <> 1 OR NOT u.enabled OR u.permissions IS NOT NULL OR u.deleted_at IS NOT NULL)
       )
       OR EXISTS (
           SELECT 1 FROM users u JOIN product_operation_node n USING (department_code)
           WHERE u.position = 'clerk' AND NOT EXISTS (
               SELECT 1 FROM user_operation_node g WHERE g.user_id = u.id AND g.operation_node_code = n.code)
       )
       OR EXISTS (
           SELECT 1 FROM users u JOIN workshop w USING (department_code)
           WHERE u.position = 'clerk' AND w.enabled AND NOT EXISTS (
               SELECT 1 FROM user_workshop g WHERE g.user_id = u.id AND g.workshop_code = w.code)
       ) THEN
        RAISE EXCEPTION '账户或授权已自定义，请先核对文员迁移映射';
    END IF;
END
$guard$;

ALTER TABLE users ADD COLUMN clerk_scope TEXT, ADD COLUMN clerk_group_code TEXT, ADD COLUMN clerk_workshop_code TEXT;
DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM users WHERE role = 'production' AND position = 'clerk');

UPDATE users u SET enabled = FALSE, deleted_at = CURRENT_TIMESTAMP, revision = revision + 1
WHERE u.role = 'production' AND u.position = 'clerk'
  AND NOT EXISTS (SELECT 1 FROM clerk_migration m WHERE m.previous_login = u.username);

UPDATE users u SET username = m.username, display_name = m.display_name, revision = u.revision + 1,
                   clerk_scope = m.clerk_scope, clerk_group_code = m.clerk_group_code,
                   clerk_workshop_code = m.clerk_workshop_code
FROM clerk_migration m WHERE u.username = m.previous_login AND u.department_code = m.department_code;

INSERT INTO users (username, display_name, role, department_code, position, password_hash,
                   clerk_scope, clerk_group_code, clerk_workshop_code)
SELECT username, display_name, 'production', department_code, 'clerk', 'scrypt$a0b967ad9337361d0d21400e6c213cb2$784c5468fe2e3de64b8da9c9854dfdf5511baa60848f8c1b42fd50425c34d4d8c1d9b5da7b142ac151de2f8eab9f53bf2478bfb601834b4cdcafb0cbf3842a12',
       clerk_scope, clerk_group_code, clerk_workshop_code
FROM clerk_migration WHERE previous_login IS NULL ORDER BY username;

ALTER TABLE users ADD CONSTRAINT ck_users_clerk_scope CHECK (
        (clerk_scope IS NOT NULL) = (role = 'production' AND position = 'clerk' AND deleted_at IS NULL)
        AND (clerk_scope IS NULL OR clerk_scope IN ('department', 'group', 'workshop'))
        AND (clerk_group_code IS NOT NULL) = (clerk_scope IS NOT DISTINCT FROM 'group')
        AND (clerk_workshop_code IS NOT NULL) = (clerk_scope IS NOT DISTINCT FROM 'workshop')
    );
ALTER TABLE users ADD CONSTRAINT fk_users_clerk_group FOREIGN KEY (clerk_group_code, department_code) REFERENCES "group" (code, department_code);
ALTER TABLE users ADD CONSTRAINT fk_users_clerk_workshop FOREIGN KEY (clerk_workshop_code, department_code) REFERENCES workshop (code, department_code);
CREATE INDEX idx_users_clerk_group ON users (clerk_group_code, department_code);
CREATE INDEX idx_users_clerk_workshop ON users (clerk_workshop_code, department_code);

DROP TABLE user_workshop, user_operation_node;
CREATE VIEW user_operation_node AS
SELECT u.id AS user_id, n.code AS operation_node_code, u.department_code
FROM users u JOIN product_operation_node n ON n.department_code = u.department_code
WHERE (u.clerk_scope = 'department' AND n.group_code IS NULL AND n.workshop_code IS NULL)
   OR (u.clerk_scope = 'group' AND n.group_code = u.clerk_group_code)
   OR (u.clerk_scope = 'workshop' AND n.workshop_code = u.clerk_workshop_code);

CREATE VIEW user_workshop AS
SELECT u.id AS user_id, w.code AS workshop_code, u.department_code
FROM users u JOIN workshop w ON w.department_code = u.department_code
WHERE w.enabled AND EXISTS (SELECT 1 FROM user_operation_node n WHERE n.user_id = u.id)
  AND (u.clerk_scope = 'department'
       OR (u.clerk_scope = 'group' AND w.group_code = u.clerk_group_code)
       OR (u.clerk_scope = 'workshop' AND w.code = u.clerk_workshop_code));

DO $verify$
BEGIN
    IF (SELECT count(*) FROM users WHERE clerk_scope IS NOT NULL) <> 19
       OR EXISTS (SELECT 1 FROM clerk_migration m LEFT JOIN users u ON u.username = m.username
                  WHERE u.id IS NULL OR NOT EXISTS (SELECT 1 FROM user_operation_node g WHERE g.user_id = u.id))
       OR EXISTS (SELECT 1 FROM product_operation_node n LEFT JOIN user_operation_node g
                  ON g.operation_node_code = n.code GROUP BY n.code, n.group_code
                  HAVING count(g.user_id) <> CASE WHEN n.group_code IS NULL THEN 1 ELSE 2 END)
    THEN RAISE EXCEPTION '文员与工序映射不完整，取消迁移';
    END IF;
END
$verify$;
