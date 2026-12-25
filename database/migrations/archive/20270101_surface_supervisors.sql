-- 开发库一次性升级。只替换表面处理部原部门主管，历史操作人不变。
BEGIN;
LOCK TABLE users IN ACCESS EXCLUSIVE MODE;
DO $$
DECLARE
    old_id bigint;
BEGIN
    FOR old_id IN SELECT id FROM users WHERE department_code = 'polishing'
        AND position = 'supervisor' AND deleted_at IS NULL AND clerk_scope IS NULL
    LOOP
        DELETE FROM user_sessions WHERE user_id = old_id;
        BEGIN
            DELETE FROM users WHERE id = old_id;
        EXCEPTION WHEN foreign_key_violation THEN
            UPDATE users SET position = 'archived', enabled = FALSE, password_hash = NULL,
                permissions = NULL, deleted_at = CURRENT_TIMESTAMP, revision = revision + 1
            WHERE id = old_id;
        END;
    END LOOP;
END;
$$;

ALTER TABLE users DROP CONSTRAINT ck_users_clerk_scope;
ALTER TABLE users ADD CONSTRAINT ck_users_clerk_scope CHECK (
        (clerk_scope IS NOT NULL) = (role = 'production' AND (position = 'clerk' OR (position = 'supervisor' AND department_code = 'polishing')) AND deleted_at IS NULL)
        AND (position <> 'supervisor' OR clerk_scope IS NULL OR clerk_scope IN ('group', 'workshop'))
        AND (clerk_scope IS NULL OR clerk_scope IN ('department', 'group', 'workshop'))
        AND (clerk_group_code IS NOT NULL) = (clerk_scope IS NOT DISTINCT FROM 'group')
        AND (clerk_workshop_code IS NOT NULL) = (clerk_scope IS NOT DISTINCT FROM 'workshop')
    );
DROP INDEX uq_users_coalesce_department_code_role_active;
CREATE UNIQUE INDEX uq_users_coalesce_department_code_role_active ON users ((COALESCE(department_code, role)), (COALESCE(clerk_scope, 'department')), (COALESCE(clerk_group_code, clerk_workshop_code, ''))) WHERE enabled AND position = 'supervisor';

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
DO $$
BEGIN
    IF (SELECT count(*) FROM users WHERE department_code = 'polishing'
        AND enabled AND position = 'supervisor') <> 2 THEN
        RAISE EXCEPTION 'Expected both surface supervisors';
    END IF;
END;
$$;
COMMIT;
