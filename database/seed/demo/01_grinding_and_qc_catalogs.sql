-- 可选开发示例；质检工人统一计件。

INSERT INTO worker (code, name, workshop_code, pay_type) VALUES
    ('WK-01', '张三', 'W-CNC1', 'piece'),
    ('WK-02', '李四', 'W-CNC2', 'time'),
    ('WK-03', '林检验员', 'W-IPQC', 'piece'),
    ('WK-IQC', '示例IQC检验员', 'W-IQC', 'piece'),
    ('WK-FQC', '示例FQC检验员', 'W-FQC', 'piece'),
    ('WK-OQC', '示例OQC检验员', 'W-OQC', 'piece'),
    ('WK-LINE', '示例线检检验员', 'W-LINE', 'piece'),
    ('WK-ASSEMBLY-01', '示例组装工人', 'W-ASSEMBLY1', 'piece');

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

INSERT INTO users (username, display_name, role, department_code, position, worker_code, password_hash)
SELECT 'inspector-' || lower(worker.code), worker.name, 'production', 'qc', 'worker', worker.code, 'scrypt$a0b967ad9337361d0d21400e6c213cb2$784c5468fe2e3de64b8da9c9854dfdf5511baa60848f8c1b42fd50425c34d4d8c1d9b5da7b142ac151de2f8eab9f53bf2478bfb601834b4cdcafb0cbf3842a12'
FROM worker JOIN workshop shop ON shop.code = worker.workshop_code
WHERE shop.department_code = 'qc';

INSERT INTO user_workshop (user_id, workshop_code, department_code)
SELECT account.id, worker.workshop_code, 'qc' FROM users account
JOIN worker ON worker.code = account.worker_code WHERE account.position = 'worker';

INSERT INTO user_operation_node (user_id, operation_node_code, department_code)
SELECT account.id, node.code, 'qc' FROM users account
JOIN worker ON worker.code = account.worker_code
JOIN product_operation_node node ON node.workshop_code = worker.workshop_code AND node.department_code = 'qc'
WHERE account.position = 'worker';
