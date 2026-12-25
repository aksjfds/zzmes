-- Run in one transaction. Keep original numbers, quantities and receipt history.
SET LOCAL search_path TO public;
SET LOCAL lock_timeout = '5s';
SELECT pg_advisory_xact_lock(hashtextextended('zzmes:reverse-posting', 0));
LOCK TABLE material_move, material_move_line, users IN SHARE ROW EXCLUSIVE MODE;
ALTER TABLE material_move DROP CONSTRAINT ck_material_move_move_type_8;
ALTER TABLE material_move DISABLE TRIGGER document_confirmation;
UPDATE material_move SET move_type='return_transfer'
WHERE move_type IN ('passed_transfer','repair_transfer');
ALTER TABLE material_move ENABLE TRIGGER document_confirmation;
ALTER TABLE material_move ADD CONSTRAINT ck_material_move_move_type_8
    CHECK (move_type IN ('requisition', 'return_transfer', 'operation_transfer', 'warehouse_in', 'scrap_in'));

-- NULL keeps role defaults. Map explicit grants in place; keep the first occurrence.
UPDATE users u SET permissions = (
    SELECT string_agg(code, ',' ORDER BY first_position)
    FROM (
        SELECT CASE
            WHEN trim(grant_code) IN ('qc:good-issue','qc:repair-original') THEN 'return:create'
            WHEN trim(grant_code) IN ('repair:receive','transfer:confirm') THEN 'return:receive'
            ELSE trim(grant_code)
        END AS code, min(pos) AS first_position
        FROM unnest(string_to_array(u.permissions, ',')) WITH ORDINALITY AS grants(grant_code, pos)
        GROUP BY 1
    ) AS merged
)
WHERE permissions ~ '(^|,)[ ]*(qc:good-issue|qc:repair-original|repair:receive|transfer:confirm)[ ]*(,|$)';
