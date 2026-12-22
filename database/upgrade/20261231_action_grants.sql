-- 仅在切换到独立授权时执行一次。默认账户由岗位目录计算，不写入自定义权限。
BEGIN;
WITH original AS (
    SELECT id, role, department_code AS dept, position, string_to_array(permissions, ',') AS codes
    FROM users
    WHERE permissions IS NOT NULL AND deleted_at IS NULL AND NOT is_system
    FOR UPDATE
), expanded AS (
    SELECT id, codes, ARRAY(
        SELECT DISTINCT code FROM (VALUES
            ('grinding:result', 'grinding:assignment-issue' = ANY(codes)),
            ('grinding:main-inspection', 'grinding:assignment-issue' = ANY(codes)),
            ('repair:result', dept NOT IN ('warehouse','qc') AND 'repair:return' = ANY(codes)),
            ('stamp:reinspect', dept = 'stamp' AND 'repair:return' = ANY(codes)),
            ('grinding:workers:view', dept <> 'warehouse' AND (position = 'clerk' OR 'grinding:workers:manage' = ANY(codes))),
            ('grinding:processes:view', dept <> 'warehouse' AND (position = 'clerk' OR 'grinding:processes:manage' = ANY(codes))),
            ('grinding:workers:add', 'grinding:workers:manage' = ANY(codes)),
            ('grinding:processes:add', 'grinding:processes:manage' = ANY(codes)),
            ('handoff:send', role = 'production'),
            ('handoff:cancel', role = 'production'),
            ('ledger:reverse', role IN ('production','business')),
            ('handoff:scrap-in', 'handoff:create' = ANY(codes)),
            ('qc:good-in', 'qc:good-issue' = ANY(codes)),
            ('handoff:move-receive', dept NOT IN ('warehouse','qc') AND 'handoff:receive' = ANY(codes)),
            ('handoff:stock-receive', dept IN ('warehouse','assembly') AND 'handoff:receive' = ANY(codes)),
            ('handoff:scrap-receive', dept = 'warehouse' AND 'handoff:receive' = ANY(codes)),
            ('warehouse:purchase-receive', dept = 'warehouse' AND 'handoff:receive' = ANY(codes)),
            ('material:document', dept NOT IN ('warehouse','qc') AND 'handoff:view' = ANY(codes)),
            ('engineering:product:route-create', 'engineering:product:flow-edit' = ANY(codes)),
            ('engineering:product:edition', 'engineering:product:version' = ANY(codes)),
            ('engineering:product:codes', 'engineering:product:edit' = ANY(codes)),
            ('customer:add', codes && ARRAY['engineering:product:add','engineering:product:edit']),
            ('order:edit', 'order:add' = ANY(codes)),
            ('order:publish', 'order:add' = ANY(codes)),
            ('order:cancel', 'order:close' = ANY(codes)),
            ('sales:stock', codes && ARRAY['sales:view','sales:add']),
            ('sales:ledger', 'sales:add' = ANY(codes)),
            ('preparation:view', 'plan:view' = ANY(codes)),
            ('preparation:confirm', 'plan:confirm' = ANY(codes)),
            ('preparation:unconfirm', 'plan:unconfirm' = ANY(codes)),
            ('preparation:complete', 'plan:complete' = ANY(codes)),
            ('preparation:cancel', 'plan:cancel' = ANY(codes)),
            ('preparation:progress', 'plan:progress' = ANY(codes)),
            ('order:progress', 'plan:progress' = ANY(codes)),
            ('plan:tasks', codes && ARRAY['plan:view','plan:progress']),
            ('handoff:view', role = 'planner' AND 'handoff:history' = ANY(codes)),
            ('material:view', role = 'planner' AND 'stock:view' = ANY(codes)),
            ('material:document', role = 'planner' AND 'stock:view' = ANY(codes)),
            ('stock:summary', role = 'planner' AND 'stock:view' = ANY(codes)),
            ('sales:records', dept = 'warehouse' AND 'warehouse:sales-confirm' = ANY(codes)),
            ('sales:records', role = 'planner' AND 'stock:view' = ANY(codes)),
            ('plan:report-view', 'plan:report-export' = ANY(codes)),
            ('assignment-report:view', 'department-report:view' = ANY(codes)),
            ('assignment-report:export', 'department-report:export' = ANY(codes)),
            ('quality-report:view', 'qc:report:view' = ANY(codes)),
            ('quality-report:export', 'qc:report:export' = ANY(codes))
        ) AS grants(code, inherited)
        WHERE inherited AND NOT (code = ANY(codes)) ORDER BY code
    ) AS additions
    FROM original
), updated AS (
    UPDATE users u SET permissions = array_to_string(e.codes || e.additions, ','), revision = u.revision + 1
    FROM expanded e WHERE e.id = u.id AND cardinality(e.additions) > 0
    RETURNING u.id
)
DELETE FROM user_sessions WHERE user_id IN (SELECT id FROM updated);
COMMIT;
