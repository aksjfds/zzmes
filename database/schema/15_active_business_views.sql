-- 业务会话只读写有效单据，审计会话直接读取 public 的完整历史。
CREATE SCHEMA IF NOT EXISTS mes_active;

CREATE VIEW mes_active.assignment AS SELECT * FROM public.assignment WHERE reversed_by IS NULL;
CREATE VIEW mes_active.repair AS SELECT * FROM public.repair WHERE reversed_by IS NULL;
CREATE VIEW mes_active.processing_record AS SELECT * FROM public.processing_record WHERE reversed_by IS NULL;
CREATE VIEW mes_active.inspection AS SELECT * FROM public.inspection WHERE reversed_by IS NULL;
CREATE VIEW mes_active.quality_assignment AS SELECT * FROM public.quality_assignment WHERE reversed_by IS NULL;
CREATE VIEW mes_active.inspection_result AS SELECT * FROM public.inspection_result WHERE reversed_by IS NULL;
CREATE VIEW mes_active.material_request AS SELECT * FROM public.material_request WHERE reversed_by IS NULL;
CREATE VIEW mes_active.material_move AS SELECT * FROM public.material_move WHERE reversed_by IS NULL;
CREATE VIEW mes_active.material_move_line AS SELECT * FROM public.material_move_line WHERE reversed_by IS NULL;
CREATE VIEW mes_active.sales_shipment AS SELECT * FROM public.sales_shipment WHERE reversed_by IS NULL;

CREATE VIEW mes_active.assignment_item AS SELECT * FROM public.assignment_item
WHERE assignment_no IN (SELECT no FROM mes_active.assignment);
CREATE VIEW mes_active.repair_item AS SELECT * FROM public.repair_item
WHERE repair_no IN (SELECT no FROM mes_active.repair);
CREATE VIEW mes_active.repair_source AS SELECT * FROM public.repair_source
WHERE repair_no IN (SELECT no FROM mes_active.repair);
CREATE VIEW mes_active.inspection_source AS SELECT * FROM public.inspection_source
WHERE inspection_no IN (SELECT no FROM mes_active.inspection);
CREATE VIEW mes_active.inspection_result_output AS SELECT * FROM public.inspection_result_output
WHERE inspection_result_no IN (SELECT no FROM mes_active.inspection_result);
CREATE VIEW mes_active.material_request_item AS SELECT * FROM public.material_request_item
WHERE request_no IN (SELECT no FROM mes_active.material_request);
CREATE VIEW mes_active.sales_shipment_item AS SELECT * FROM public.sales_shipment_item
WHERE shipment_no IN (SELECT no FROM mes_active.sales_shipment);
CREATE VIEW mes_active.sales_shipment_line AS SELECT * FROM public.sales_shipment_line
WHERE shipment_no IN (SELECT no FROM mes_active.sales_shipment);
