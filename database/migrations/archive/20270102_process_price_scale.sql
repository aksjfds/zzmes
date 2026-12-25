BEGIN;
LOCK TABLE public.process_set_member IN ACCESS EXCLUSIVE MODE;

-- 已使用的路线价格不可改，禁止转换类型时隐式舍入。
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.process_set_member
        WHERE unit_price <> trunc(unit_price, 2) OR unit_price = 'NaN'::numeric
    ) THEN
        RAISE EXCEPTION '存在无法无损转换的加工单价，迁移已取消';
    END IF;
END;
$$;

ALTER TABLE public.process_set_member ALTER COLUMN unit_price TYPE NUMERIC(14, 2);
COMMIT;
