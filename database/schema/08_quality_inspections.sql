-- 新版开发重建基线。跨表外键在 12_cross_table_references.sql 统一建立。

CREATE TABLE inspection (
    sent_by BIGINT,
    sent_at TIMESTAMPTZ,
    sent_ledger_no TEXT,
    CONSTRAINT ck_inspection_send CHECK ((sent_by IS NULL) = (sent_at IS NULL) AND (sent_at IS NULL) = (sent_ledger_no IS NULL) AND (sent_at IS NOT NULL OR reversed_by IS NOT NULL) AND sent_at >= created_at AND (received_at IS NULL OR (sent_at IS NOT NULL AND received_at >= sent_at))),
    received_quantity BIGINT,
    CONSTRAINT ck_inspection_received_quantity CHECK ((received_at IS NULL) = (received_quantity IS NULL) AND received_quantity BETWEEN 1 AND quantity),
    received_by BIGINT,
    received_at TIMESTAMPTZ,
    received_ledger_no TEXT,
    CONSTRAINT ck_inspection_receipt CHECK ((received_by IS NULL) = (received_at IS NULL) AND (received_at IS NULL) = (received_ledger_no IS NULL) AND received_at >= created_at),
    reversed_by TEXT,
    no TEXT NOT NULL,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_ledger_no TEXT NOT NULL,
    processing_record_no TEXT,
    qc_task_id BIGINT NOT NULL,
    qc_node_code TEXT NOT NULL,
    qc_department_code TEXT GENERATED ALWAYS AS ('qc'::TEXT) STORED NOT NULL,
    inspection_workshop_code TEXT NOT NULL,
    task_id BIGINT NOT NULL,
    stock_id BIGINT NOT NULL,
    inspection_type TEXT NOT NULL,
    quantity BIGINT NOT NULL,
    PRIMARY KEY (no),
    CONSTRAINT ck_inspection_btrim_1 CHECK (btrim(no) <> ''),
    CONSTRAINT uq_inspection_no_processing_record_no UNIQUE (no, processing_record_no),
    CONSTRAINT ck_inspection_quantity CHECK (quantity BETWEEN 1 AND 9007199254740991),
    CONSTRAINT ck_inspection_type CHECK ((inspection_type = 'process' AND processing_record_no IS NOT NULL AND task_id = qc_task_id) OR (inspection_type = 'main' AND task_id <> qc_task_id) OR (inspection_type = 'freeze' AND task_id = qc_task_id))
);
CREATE INDEX idx_inspection_sent_ledger ON inspection (sent_ledger_no) WHERE sent_ledger_no IS NOT NULL;
CREATE INDEX idx_inspection_received_by ON inspection (received_by) WHERE received_by IS NOT NULL;
CREATE INDEX idx_inspection_received_ledger ON inspection (received_ledger_no) WHERE received_ledger_no IS NOT NULL;
CREATE INDEX idx_inspection_task_id ON inspection (task_id);
CREATE INDEX idx_inspection_stock_id ON inspection (stock_id);
CREATE INDEX idx_inspection_qc_task_id_created_at_no ON inspection (qc_task_id, created_at, no);
CREATE INDEX idx_inspection_inspection_workshop_code_created_at_no ON inspection (inspection_workshop_code, created_at, no);
CREATE INDEX idx_inspection_qc_node_code_qc_department_code_inspect_3d2738b4 ON inspection (qc_node_code, qc_department_code, inspection_workshop_code);
CREATE INDEX idx_inspection_created_by_reference ON inspection (created_by);
CREATE INDEX idx_inspection_created_ledger_no_reference ON inspection (created_ledger_no);

CREATE TABLE quality_assignment (
    reversed_by TEXT,
    no TEXT NOT NULL,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_ledger_no TEXT NOT NULL,
    inspection_no TEXT NOT NULL,
    inspector_worker_code TEXT NOT NULL,
    PRIMARY KEY (no),
    CONSTRAINT ck_quality_assignment_btrim_1 CHECK (btrim(no) <> ''),
    CONSTRAINT uq_quality_assignment_no_inspection_no UNIQUE (no, inspection_no)
);

CREATE INDEX idx_quality_assignment_inspector_worker_code_created_at_no ON quality_assignment (inspector_worker_code, created_at, no);
CREATE INDEX idx_quality_assignment_created_by_reference ON quality_assignment (created_by);
CREATE INDEX idx_quality_assignment_created_ledger_no_reference ON quality_assignment (created_ledger_no);

CREATE TABLE inspection_result (
    reversed_by TEXT,
    no TEXT NOT NULL,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    created_ledger_no TEXT NOT NULL,
    processing_record_no TEXT,
    quality_assignment_no TEXT,
    passed_quantity BIGINT NOT NULL DEFAULT 0,
    repair_quantity BIGINT NOT NULL DEFAULT 0,
    scrap_quantity BIGINT NOT NULL DEFAULT 0,
    lost_quantity BIGINT NOT NULL DEFAULT 0,
    task_id BIGINT NOT NULL,
    stock_id BIGINT NOT NULL,
    inspection_no TEXT,
    PRIMARY KEY (no),
    CONSTRAINT ck_inspection_result_btrim_1 CHECK (btrim(no) <> ''),
    CONSTRAINT ck_inspection_result_passed_quantity_6 CHECK (passed_quantity BETWEEN 0 AND 9007199254740991),
    CONSTRAINT ck_inspection_result_repair_quantity_7 CHECK (repair_quantity BETWEEN 0 AND 9007199254740991),
    CONSTRAINT ck_inspection_result_scrap_quantity_8 CHECK (scrap_quantity BETWEEN 0 AND 9007199254740991),
    CONSTRAINT ck_inspection_result_lost_quantity_9 CHECK (lost_quantity BETWEEN 0 AND 9007199254740991),
    CONSTRAINT ck_inspection_result_passed_quantity_10 CHECK (passed_quantity::NUMERIC + repair_quantity + scrap_quantity + lost_quantity BETWEEN 1 AND 9007199254740991),
    CONSTRAINT ck_inspection_result_source CHECK ((inspection_no IS NULL AND quality_assignment_no IS NULL AND processing_record_no IS NOT NULL) OR (inspection_no IS NOT NULL AND quality_assignment_no IS NOT NULL))
);
CREATE INDEX idx_inspection_result_task_id ON inspection_result (task_id);
CREATE INDEX idx_inspection_result_stock_id ON inspection_result (stock_id);
CREATE INDEX idx_inspection_result_created_by_reference ON inspection_result (created_by);
CREATE INDEX idx_inspection_result_created_ledger_no_reference ON inspection_result (created_ledger_no);

CREATE TABLE inspection_result_output (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY NOT NULL,
    inspection_result_no TEXT NOT NULL,
    result_type TEXT NOT NULL,
    ledger_line_id BIGINT NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_inspection_result_output_ledger_line_id UNIQUE (ledger_line_id),
    CONSTRAINT ck_inspection_result_output_result_type_4 CHECK (result_type IN ('passed', 'repair', 'scrap'))
);

CREATE INDEX idx_inspection_result_output_inspection_result_no_resu_e0b45e2f ON inspection_result_output (inspection_result_no, result_type, id);

CREATE TABLE inspection_source (
    inspection_no TEXT NOT NULL,
    source_ledger_line_id BIGINT NOT NULL,
    stock_in_operation_id BIGINT NOT NULL,
    quantity BIGINT NOT NULL,
    PRIMARY KEY (inspection_no, source_ledger_line_id),
    CONSTRAINT ck_inspection_source_quantity CHECK (quantity BETWEEN 1 AND 9007199254740991)
);
CREATE INDEX idx_inspection_source_source_ledger_line_id ON inspection_source (source_ledger_line_id);
CREATE INDEX idx_inspection_source_stock_in_operation_id ON inspection_source (stock_in_operation_id);

CREATE INDEX idx_inspection_reversed_by ON inspection (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_inspection_processing_record_no ON inspection (processing_record_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_processing_record_no_history ON inspection (processing_record_no);

CREATE INDEX idx_quality_assignment_reversed_by ON quality_assignment (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_quality_assignment_inspection_no ON quality_assignment (inspection_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_quality_assignment_inspection_no_history ON quality_assignment (inspection_no);

CREATE INDEX idx_inspection_result_reversed_by ON inspection_result (reversed_by) WHERE reversed_by IS NOT NULL;
CREATE UNIQUE INDEX uq_inspection_result_processing_record_no ON inspection_result (processing_record_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_result_processing_record_no_history ON inspection_result (processing_record_no);
CREATE UNIQUE INDEX uq_inspection_result_quality_assignment_no ON inspection_result (quality_assignment_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_result_quality_assignment_no_history ON inspection_result (quality_assignment_no);
CREATE UNIQUE INDEX uq_inspection_result_inspection_no ON inspection_result (inspection_no) WHERE reversed_by IS NULL;
CREATE INDEX idx_inspection_result_inspection_no_history ON inspection_result (inspection_no);
