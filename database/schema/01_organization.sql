-- 新版开发重建基线。跨表外键在 15_constraints.sql 统一建立。

CREATE TABLE department (
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (code),
    CONSTRAINT ck_department_btrim_1 CHECK (btrim(code) <> ''),
    CONSTRAINT uq_department_name UNIQUE (name)
);


CREATE TABLE "group" (
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    department_code TEXT NOT NULL,
    PRIMARY KEY (code),
    CONSTRAINT ck_group_btrim_1 CHECK (btrim(code) <> ''),
    CONSTRAINT uq_group_code_department_code UNIQUE (code, department_code),
    CONSTRAINT uq_group_department_code_name UNIQUE (department_code, name)
);


CREATE TABLE workshop (
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    department_code TEXT NOT NULL,
    group_code TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (code),
    CONSTRAINT ck_workshop_btrim_1 CHECK (btrim(code) <> ''),
    CONSTRAINT uq_workshop_code_department_code UNIQUE (code, department_code),
    CONSTRAINT uq_workshop_department_code_name UNIQUE (department_code, name)
);

CREATE INDEX idx_workshop_group_code_department_code ON workshop (group_code, department_code);

CREATE TABLE worker (
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    department_code TEXT NOT NULL,
    workshop_code TEXT,
    pay_type TEXT NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (code),
    CONSTRAINT ck_worker_placement CHECK ((department_code = 'outsource') = (workshop_code IS NULL)),
    CONSTRAINT ck_worker_btrim_1 CHECK (btrim(code) <> ''),
    CONSTRAINT uq_worker_code_workshop_code UNIQUE (code, workshop_code),
    CONSTRAINT ck_worker_pay_type_4 CHECK (pay_type IN ('piece', 'time'))
);

CREATE INDEX idx_worker_department_code_code ON worker (department_code, code);
CREATE INDEX idx_worker_workshop_code_code ON worker (workshop_code, code);

CREATE TABLE process (
    group_code TEXT,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    department_code TEXT NOT NULL,
    workshop_code TEXT,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (code),
    CONSTRAINT ck_process_placement CHECK ((department_code = 'outsource' AND workshop_code IS NULL AND group_code IS NULL) OR (department_code <> 'outsource' AND num_nonnulls(workshop_code, group_code) = 1)),
    CONSTRAINT ck_process_btrim_1 CHECK (btrim(code) <> ''),
    CONSTRAINT uq_process_code_workshop_code UNIQUE (code, workshop_code)
);

CREATE INDEX idx_process_group_department ON process (group_code, department_code);
CREATE INDEX idx_process_workshop_code_code ON process (workshop_code, code);
CREATE INDEX idx_process_department_code_code ON process (department_code, code);
