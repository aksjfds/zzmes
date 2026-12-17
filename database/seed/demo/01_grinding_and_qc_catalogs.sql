-- 可选开发示例；质检工人统一计件。

INSERT INTO worker (code, name, department_code, workshop_code, pay_type)
SELECT w.code, w.name, s.department_code, w.workshop_code, w.pay_type
FROM (VALUES
    ('WK-01', '张三', 'W-CNC1', 'piece'),
    ('WK-02', '李四', 'W-CNC2', 'time'),
    ('WK-03', '林检验员', 'W-IPQC', 'piece'),
    ('WK-IQC', '示例IQC检验员', 'W-IQC', 'piece'),
    ('WK-FQC', '示例FQC检验员', 'W-FQC', 'piece'),
    ('WK-OQC', '示例OQC检验员', 'W-OQC', 'piece'),
    ('WK-LINE', '示例线检检验员', 'W-LINE', 'piece'),
    ('WK-ASSEMBLY-01', '示例组装工人', 'W-ASSEMBLY1', 'piece')
) AS w(code, name, workshop_code, pay_type)
JOIN workshop s ON s.code = w.workshop_code;

INSERT INTO process (code, name, department_code, workshop_code) VALUES
    ('P-NC-01', 'NC 加工', 'machining', 'W-NC'),
    ('P-CNC1-01', '粗加工', 'machining', 'W-CNC1'),
    ('P-CNC2-01', '粗加工', 'machining', 'W-CNC2'),
    ('P-CNC2-02', '精加工', 'machining', 'W-CNC2'),
    ('P-IPQC-01', 'IPQC', 'qc', 'W-IPQC'),
    ('P-IQC-01', '示例IQC检验', 'qc', 'W-IQC'),
    ('P-FQC-01', '示例FQC检验', 'qc', 'W-FQC'),
    ('P-OQC-01', '示例OQC检验', 'qc', 'W-OQC'),
    ('P-LINE-01', '示例LINE检验', 'qc', 'W-LINE'),
    ('P-ASSEMBLY1-01', '组装', 'assembly', 'W-ASSEMBLY1');

-- 以下车间派工示例只建档案，不生成登录账户。
INSERT INTO worker (code, name, department_code, workshop_code, pay_type)
SELECT w.code, w.name, s.department_code, w.workshop_code, w.pay_type
FROM (VALUES
    ('WK-101', '王建国', 'W-FORGE', 'piece'),
    ('WK-102', '李志强', 'W-FORGE', 'time'),
    ('WK-103', '陈伟', 'W-CNC1', 'piece'),
    ('WK-104', '刘建华', 'W-CNC1', 'time'),
    ('WK-105', '张海涛', 'W-CNC2', 'piece'),
    ('WK-106', '黄志明', 'W-CNC2', 'time'),
    ('WK-107', '赵勇', 'W-NC', 'piece'),
    ('WK-108', '吴俊杰', 'W-NC', 'time'),
    ('WK-109', '周建军', 'W-DRILL', 'piece'),
    ('WK-110', '徐志远', 'W-DRILL', 'time'),
    ('WK-111', '林志强', 'W-POLISHING1', 'piece'),
    ('WK-112', '郑伟东', 'W-POLISHING1', 'time'),
    ('WK-113', '罗建成', 'W-POLISHING2', 'piece'),
    ('WK-114', '谢海峰', 'W-POLISHING2', 'time'),
    ('WK-115', '梁永强', 'W-SANDING', 'piece'),
    ('WK-116', '何志斌', 'W-SANDING', 'time'),
    ('WK-117', '唐建明', 'W-AUTO-SURFACE-GRINDING', 'piece'),
    ('WK-118', '冯国强', 'W-AUTO-SURFACE-GRINDING', 'time'),
    ('WK-119', '邓志华', 'W-SURFACE-LAPPING', 'piece'),
    ('WK-120', '曹文杰', 'W-SURFACE-LAPPING', 'time'),
    ('WK-121', '曾海龙', 'W-FINISHING', 'piece'),
    ('WK-122', '彭建辉', 'W-FINISHING', 'time'),
    ('WK-123', '马志勇', 'W-VIBRATION', 'piece'),
    ('WK-124', '胡永明', 'W-VIBRATION', 'time'),
    ('WK-125', '孙建平', 'W-WELD', 'piece'),
    ('WK-126', '高志伟', 'W-WELD', 'time'),
    ('WK-127', '陈丽华', 'W-ASSEMBLY1', 'piece'),
    ('WK-128', '李秀兰', 'W-ASSEMBLY1', 'time'),
    ('WK-129', '王小芳', 'W-ASSEMBLY2', 'piece'),
    ('WK-130', '刘美玲', 'W-ASSEMBLY2', 'time'),
    ('WK-131', '张晓燕', 'W-ASSEMBLY3', 'piece'),
    ('WK-132', '黄丽珍', 'W-ASSEMBLY3', 'time'),
    ('WK-133', '周晓玲', 'W-IQC', 'piece'),
    ('WK-134', '吴秀英', 'W-IQC', 'piece'),
    ('WK-135', '林美娟', 'W-IPQC', 'piece'),
    ('WK-136', '郑丽娜', 'W-IPQC', 'piece'),
    ('WK-137', '罗晓红', 'W-FQC', 'piece'),
    ('WK-138', '谢文静', 'W-FQC', 'piece'),
    ('WK-139', '梁雪梅', 'W-OQC', 'piece'),
    ('WK-140', '何丽萍', 'W-OQC', 'piece'),
    ('WK-141', '徐小敏', 'W-LINE', 'piece'),
    ('WK-142', '陈静怡', 'W-LINE', 'piece')
) AS w(code, name, workshop_code, pay_type)
JOIN workshop s ON s.code = w.workshop_code;

INSERT INTO process (code, name, department_code, workshop_code) VALUES
    ('P-FORGE-01', '冲压成型', 'stamp', 'W-FORGE'),
    ('P-CNC1-02', '精加工', 'machining', 'W-CNC1'),
    ('P-CNC2-03', '铣削加工', 'machining', 'W-CNC2'),
    ('P-NC-02', '数控车削', 'machining', 'W-NC'),
    ('P-DRILL-01', '钻孔', 'machining', 'W-DRILL'),
    ('P-POLISHING1-01', '粗抛', 'polishing', 'W-POLISHING1'),
    ('P-POLISHING2-01', '精抛', 'polishing', 'W-POLISHING2'),
    ('P-SANDING-01', '砂带打磨', 'polishing', 'W-SANDING'),
    ('P-AUTO-SURFACE-GRINDING-01', '自动平磨', 'polishing', 'W-AUTO-SURFACE-GRINDING'),
    ('P-SURFACE-LAPPING-01', '平面研磨', 'polishing', 'W-SURFACE-LAPPING'),
    ('P-FINISHING-01', '表面清光', 'polishing', 'W-FINISHING'),
    ('P-VIBRATION-01', '振动研磨', 'polishing', 'W-VIBRATION'),
    ('P-WELD-01', '激光焊接', 'assembly', 'W-WELD'),
    ('P-ASSEMBLY1-02', '配件预装', 'assembly', 'W-ASSEMBLY1'),
    ('P-ASSEMBLY2-01', '部件组装', 'assembly', 'W-ASSEMBLY2'),
    ('P-ASSEMBLY3-01', '成品总装', 'assembly', 'W-ASSEMBLY3'),
    ('P-IQC-02', '来料检验', 'qc', 'W-IQC'),
    ('P-IPQC-02', '制程检验', 'qc', 'W-IPQC'),
    ('P-FQC-02', '成品检验', 'qc', 'W-FQC'),
    ('P-OQC-02', '出货检验', 'qc', 'W-OQC'),
    ('P-LINE-02', '生产线检验', 'qc', 'W-LINE');

INSERT INTO worker (code, name, department_code, workshop_code, pay_type) VALUES
    ('WK-OUT-01', '宏达电镀厂', 'outsource', NULL, 'piece'),
    ('WK-OUT-02', '恒辉喷涂厂', 'outsource', NULL, 'piece'),
    ('WK-OUT-03', '鑫源热处理厂', 'outsource', NULL, 'piece'),
    ('WK-OUT-04', '永盛氧化厂', 'outsource', NULL, 'piece');
