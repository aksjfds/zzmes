-- 仅在旧授权切换时执行一次。岗位默认权限由账户模块提供。
BEGIN;
WITH original AS (
    SELECT id, department_code, position, string_to_array(permissions, ',') AS codes
    FROM users
    WHERE department_code IN ('stamp', 'machining', 'polishing', 'assembly')
      AND permissions IS NOT NULL AND deleted_at IS NULL
    FOR UPDATE
), grants AS (
    SELECT id, codes, array_remove(ARRAY[
        CASE WHEN position = 'clerk' OR 'grinding:processes:manage' = ANY(codes) THEN 'process-route:view' END,
        CASE WHEN position = 'supervisor' AND 'grinding:processes:manage' = ANY(codes) THEN 'process-route:create' END,
        CASE WHEN 'grinding:assign' = ANY(codes) THEN 'process-route:configure' END,
        CASE WHEN department_code = 'stamp' AND 'grinding:assignment-issue' = ANY(codes) THEN 'stamp:output' END
    ], NULL) AS additions
    FROM original
    WHERE NOT codes && ARRAY['process-route:view','process-route:create','process-route:configure','stamp:output']
), updated AS (
    UPDATE users u SET permissions = array_to_string(g.codes || g.additions, ','), revision = u.revision + 1
    FROM grants g WHERE u.id = g.id AND cardinality(g.additions) > 0
    RETURNING u.id
)
DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM updated);
COMMIT;
