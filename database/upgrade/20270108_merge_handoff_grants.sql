-- 仅移除独立发出权限。空授权保留为空字符串，NULL 继续使用岗位默认值。
BEGIN;
SET LOCAL lock_timeout = '5s';
WITH changed AS (
    UPDATE users
    SET permissions = array_to_string(array_remove(string_to_array(permissions, ','), 'handoff:send'), ','),
        revision = revision + 1
    WHERE 'handoff:send' = ANY(string_to_array(permissions, ','))
    RETURNING id
)
DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM changed);
COMMIT;
