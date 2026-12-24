BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL search_path = public;
LOCK TABLE sales_shipment_item, sales_shipment_line IN ACCESS EXCLUSIVE MODE;
-- 每条旧记录的版本和版号必须已完整保存在出库行。
DO $$
BEGIN
    IF EXISTS (
        SELECT FROM sales_shipment_item i WHERE NOT EXISTS (
            SELECT FROM sales_shipment_line l WHERE
              (l.shipment_no,l.order_item_id,l.product_code,l.version,l.edition) =
              (i.shipment_no,i.order_item_id,i.product_code,i.version,i.edition)
        )
    ) THEN
        RAISE EXCEPTION 'Missing sales shipment line for historical edition';
    END IF;
END $$;
DROP VIEW mes_active.sales_shipment_item;
ALTER TABLE sales_shipment_line DROP CONSTRAINT fk_sales_shipment_line_shipment_no_order_item_id_produ_1d4f5e61;
ALTER TABLE sales_shipment_item
    DROP CONSTRAINT fk_sales_shipment_item_product_code_version_edition,
    DROP CONSTRAINT uq_sales_shipment_item_shipment_no_order_item_id_produ_154b5485,
    DROP COLUMN version, DROP COLUMN edition,
    ADD CONSTRAINT uq_sales_shipment_item_product UNIQUE (shipment_no, order_item_id, product_code);
ALTER TABLE sales_shipment_item ADD CONSTRAINT fk_sales_shipment_item_product FOREIGN KEY (product_code) REFERENCES product (code);
ALTER TABLE sales_shipment_line ADD CONSTRAINT fk_sales_shipment_line_product FOREIGN KEY (shipment_no, order_item_id, product_code) REFERENCES sales_shipment_item (shipment_no, order_item_id, product_code);
ALTER TABLE sales_shipment_line ADD CONSTRAINT fk_sales_shipment_line_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
CREATE VIEW mes_active.sales_shipment_item AS SELECT * FROM public.sales_shipment_item
WHERE shipment_no IN (SELECT no FROM mes_active.sales_shipment);
COMMIT;
