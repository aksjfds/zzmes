-- 在单个事务中执行。出现被引用的旧范围时整笔回滚，保留历史。
SET LOCAL lock_timeout = '5s';
LOCK TABLE processing_route, processing_route_step, operation_task, assignment IN SHARE ROW EXCLUSIVE MODE;
LOCK TABLE product_operation_node IN SHARE MODE;

CREATE TEMP TABLE invalid_processing_routes ON COMMIT DROP AS
SELECT r.id FROM processing_route r
WHERE NOT EXISTS (
    SELECT 1 FROM product_operation_node n
    WHERE n.department_code = r.department_code AND n.department_code NOT IN ('qc', 'warehouse')
      AND n.workshop_code IS NULL
      AND ((r.scope_kind = 'department' AND r.scope_code = n.department_code AND n.group_code IS NULL)
        OR (r.scope_kind = 'group' AND r.scope_code = n.group_code))
);

DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM operation_task WHERE processing_route_id IN (SELECT id FROM invalid_processing_routes))
       OR EXISTS (SELECT 1 FROM assignment WHERE processing_route_id IN (SELECT id FROM invalid_processing_routes)) THEN
        RAISE EXCEPTION '旧范围已被任务或派工引用，取消迁移并保留历史';
    END IF;
END
$guard$;

DELETE FROM processing_route_step WHERE processing_route_id IN (SELECT id FROM invalid_processing_routes);
DELETE FROM processing_route WHERE id IN (SELECT id FROM invalid_processing_routes);
ALTER TABLE processing_route DROP CONSTRAINT ck_processing_route_scope_kind_3,
    ADD CONSTRAINT ck_processing_route_scope_kind_3 CHECK (scope_kind IN ('department', 'group'));
DROP TRIGGER scope_parent_workshop ON workshop;

CREATE OR REPLACE FUNCTION check_processing_scope() RETURNS TRIGGER
LANGUAGE plpgsql AS $function$
BEGIN
    PERFORM 1 FROM product_operation_node n
    WHERE n.department_code = NEW.department_code
      AND n.department_code NOT IN ('qc', 'warehouse')
      AND n.workshop_code IS NULL
      AND ((NEW.scope_kind = 'department' AND NEW.scope_code = n.department_code AND n.group_code IS NULL)
        OR (NEW.scope_kind = 'group' AND NEW.scope_code = n.group_code))
    FOR SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Processing route requires a matching department or group operation' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$function$;
