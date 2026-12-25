-- 仅同步报表目录。原用户授权不变，新增报表均需单独勾选。
WITH catalogue(department_code, permission_code, default_enabled, label, group_name) AS (
    VALUES
    ('business', 'report:orders:view', FALSE, '查看客户订单表', '生产报表'),
    ('business', 'report:orders:export', FALSE, '导出客户订单表', '生产报表'),
    ('business', 'report:shipments:view', FALSE, '查看销售出库表', '生产报表'),
    ('business', 'report:shipments:export', FALSE, '导出销售出库表', '生产报表'),
    ('warehouse', 'report:shipments:view', FALSE, '查看销售出库表', '生产报表'),
    ('warehouse', 'report:shipments:export', FALSE, '导出销售出库表', '生产报表'),
    ('stamp', 'department-report:view', TRUE, '查看出料表', '生产报表'),
    ('stamp', 'department-report:export', FALSE, '导出出料表', '生产报表'),
    ('stamp', 'assignment-report:view', TRUE, '查看派工表', '生产报表'),
    ('stamp', 'assignment-report:export', FALSE, '导出派工表', '生产报表'),
    ('machining', 'assignment-report:view', TRUE, '查看派工表', '生产报表'),
    ('machining', 'assignment-report:export', FALSE, '导出派工表', '生产报表'),
    ('polishing', 'assignment-report:view', TRUE, '查看派工表', '生产报表'),
    ('polishing', 'assignment-report:export', FALSE, '导出派工表', '生产报表'),
    ('assembly', 'assignment-report:view', TRUE, '查看派工表', '生产报表'),
    ('assembly', 'assignment-report:export', FALSE, '导出派工表', '生产报表'),
    ('stamp', 'report:piecework:view', FALSE, '查看计件表', '生产报表'),
    ('stamp', 'report:piecework:export', FALSE, '导出计件表', '生产报表'),
    ('machining', 'report:piecework:view', FALSE, '查看计件表', '生产报表'),
    ('machining', 'report:piecework:export', FALSE, '导出计件表', '生产报表'),
    ('polishing', 'report:piecework:view', FALSE, '查看计件表', '生产报表'),
    ('polishing', 'report:piecework:export', FALSE, '导出计件表', '生产报表'),
    ('assembly', 'report:piecework:view', FALSE, '查看计件表', '生产报表'),
    ('assembly', 'report:piecework:export', FALSE, '导出计件表', '生产报表'),
    ('qc', 'report:piecework:view', FALSE, '查看计件表', '生产报表'),
    ('qc', 'report:piecework:export', FALSE, '导出计件表', '生产报表'),
    ('stamp', 'report:hourly:view', FALSE, '查看计时表', '生产报表'),
    ('stamp', 'report:hourly:export', FALSE, '导出计时表', '生产报表'),
    ('machining', 'report:hourly:view', FALSE, '查看计时表', '生产报表'),
    ('machining', 'report:hourly:export', FALSE, '导出计时表', '生产报表'),
    ('polishing', 'report:hourly:view', FALSE, '查看计时表', '生产报表'),
    ('polishing', 'report:hourly:export', FALSE, '导出计时表', '生产报表'),
    ('assembly', 'report:hourly:view', FALSE, '查看计时表', '生产报表'),
    ('assembly', 'report:hourly:export', FALSE, '导出计时表', '生产报表'),
    ('qc', 'report:hourly:view', FALSE, '查看计时表', '生产报表'),
    ('qc', 'report:hourly:export', FALSE, '导出计时表', '生产报表'),
    ('machining', 'report:repairs:view', FALSE, '查看返修表', '生产报表'),
    ('machining', 'report:repairs:export', FALSE, '导出返修表', '生产报表'),
    ('polishing', 'report:repairs:view', FALSE, '查看返修表', '生产报表'),
    ('polishing', 'report:repairs:export', FALSE, '导出返修表', '生产报表'),
    ('assembly', 'report:repairs:view', FALSE, '查看返修表', '生产报表'),
    ('assembly', 'report:repairs:export', FALSE, '导出返修表', '生产报表'),
    ('outsource', 'report:repairs:view', FALSE, '查看返修表', '生产报表'),
    ('outsource', 'report:repairs:export', FALSE, '导出返修表', '生产报表'),
    ('assembly', 'report:components:view', FALSE, '查看配件消耗表', '生产报表'),
    ('assembly', 'report:components:export', FALSE, '导出配件消耗表', '生产报表'),
    ('outsource', 'report:outsourcing:view', FALSE, '查看委外表', '生产报表'),
    ('outsource', 'report:outsourcing:export', FALSE, '导出委外表', '生产报表'),
    ('outsource', 'report:settlement:view', FALSE, '查看委外结算表', '生产报表'),
    ('outsource', 'report:settlement:export', FALSE, '导出委外结算表', '生产报表'),
    ('qc', 'quality-report:view', TRUE, '查看质检表', '生产报表'),
    ('qc', 'quality-report:export', FALSE, '导出质检表', '生产报表'),
    ('qc', 'qc:report:view', TRUE, '查看派检表', '生产报表'),
    ('qc', 'qc:report:export', FALSE, '导出派检表', '生产报表'),
    ('warehouse', 'report:inventory:view', FALSE, '查看库存收发表', '生产报表'),
    ('warehouse', 'report:inventory:export', FALSE, '导出库存收发表', '生产报表'),
    ('warehouse', 'report:inbound:view', FALSE, '查看入库表', '生产报表'),
    ('warehouse', 'report:inbound:export', FALSE, '导出入库表', '生产报表'),
    ('warehouse', 'report:warehouse-issues:view', FALSE, '查看发料表', '生产报表'),
    ('warehouse', 'report:warehouse-issues:export', FALSE, '导出发料表', '生产报表'),
    ('warehouse', 'report:purchases:view', FALSE, '查看外购入库表', '生产报表'),
    ('warehouse', 'report:purchases:export', FALSE, '导出外购入库表', '生产报表')
), codes AS (
    INSERT INTO permission (code, label, group_name)
    SELECT DISTINCT permission_code, label, group_name FROM catalogue
    ON CONFLICT (code) DO UPDATE SET label = EXCLUDED.label, group_name = EXCLUDED.group_name
    RETURNING code
)
INSERT INTO department_permission (department_code, permission_code, default_enabled, label, group_name)
SELECT c.* FROM catalogue c JOIN codes ON codes.code = c.permission_code
ON CONFLICT (department_code, permission_code) DO UPDATE SET
    label = EXCLUDED.label, group_name = EXCLUDED.group_name;

-- 移除不再使用的目录项，保留 user_permission 中的历史授权。
DELETE FROM department_permission
WHERE (department_code IN ('machining','polishing','assembly','qc')
       AND permission_code IN ('department-report:view','department-report:export'))
   OR (department_code = 'qc' AND permission_code IN ('assignment-report:view','assignment-report:export'))
   OR (department_code = 'polishing' AND permission_code IN ('grinding:report:view','grinding:report:export'));
