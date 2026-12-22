-- 权限拆分时仅执行一次。冲压默认关闭返修派工，默认授权由账户模块计算。
BEGIN;
WITH updated AS (
    UPDATE users
    SET permissions = permissions || ',repair:return', revision = revision + 1
    WHERE department_code = 'stamp' AND position IN ('supervisor', 'clerk')
      AND deleted_at IS NULL AND permissions IS NOT NULL
      AND 'repair:receive' = ANY(string_to_array(permissions, ','))
      AND NOT ('repair:return' = ANY(string_to_array(permissions, ',')))
    RETURNING id
)
DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM updated);

WITH updated AS (
    UPDATE users
    SET permissions = permissions || ',repair:assign', revision = revision + 1
    WHERE department_code IN ('machining', 'polishing', 'assembly', 'outsource', 'purchase')
      AND deleted_at IS NULL AND permissions IS NOT NULL
      AND 'grinding:assign' = ANY(string_to_array(permissions, ','))
      AND NOT ('repair:assign' = ANY(string_to_array(permissions, ',')))
    RETURNING id
)
DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM updated);
COMMIT;
