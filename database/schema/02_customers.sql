-- 新版开发重建基线。跨表外键在 12_cross_table_references.sql 统一建立。

CREATE TABLE customer (
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (code),
    CONSTRAINT ck_customer_btrim_1 CHECK (btrim(code) <> ''),
    CONSTRAINT ck_customer_btrim_2 CHECK (btrim(name) <> '')
);

CREATE INDEX idx_customer_name_code ON customer (name, code);
