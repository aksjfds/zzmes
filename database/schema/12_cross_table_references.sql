-- 先定义全部父子表，再声明真实外键；仅必要的操作循环引用延迟至提交。

ALTER TABLE "group" ADD CONSTRAINT fk_group_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE workshop ADD CONSTRAINT fk_workshop_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE workshop ADD CONSTRAINT fk_workshop_group_code_department_code FOREIGN KEY (group_code, department_code) REFERENCES "group" (code, department_code);
ALTER TABLE worker ADD CONSTRAINT fk_worker_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE worker ADD CONSTRAINT fk_worker_workshop_department FOREIGN KEY (workshop_code, department_code) REFERENCES workshop (code, department_code);
ALTER TABLE process ADD CONSTRAINT fk_process_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE process ADD CONSTRAINT fk_process_group_department FOREIGN KEY (group_code, department_code) REFERENCES "group" (code, department_code);
ALTER TABLE process ADD CONSTRAINT fk_process_workshop_code_department_code FOREIGN KEY (workshop_code, department_code) REFERENCES workshop (code, department_code);
ALTER TABLE users ADD CONSTRAINT fk_users_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE user_sessions ADD CONSTRAINT fk_user_sessions_user_id FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE;
ALTER TABLE department_permission ADD CONSTRAINT fk_department_permission_code FOREIGN KEY (permission_code) REFERENCES permission (code);
ALTER TABLE user_permission ADD CONSTRAINT fk_user_permission_user FOREIGN KEY (user_id) REFERENCES users (id);
ALTER TABLE user_permission ADD CONSTRAINT fk_user_permission_code FOREIGN KEY (permission_code) REFERENCES permission (code);
ALTER TABLE user_scope ADD CONSTRAINT fk_user_scope_user FOREIGN KEY (user_id) REFERENCES users (id);
ALTER TABLE permission_log ADD CONSTRAINT fk_permission_log_user FOREIGN KEY (user_id) REFERENCES users (id);
ALTER TABLE permission_log ADD CONSTRAINT fk_permission_log_operator FOREIGN KEY (operator_id) REFERENCES users (id);
ALTER TABLE product_version ADD CONSTRAINT fk_product_version_product_code FOREIGN KEY (product_code) REFERENCES product (code);
ALTER TABLE product_edition ADD CONSTRAINT fk_product_edition_product_code_version FOREIGN KEY (product_code, version) REFERENCES product_version (product_code, version);
ALTER TABLE product_mapping ADD CONSTRAINT fk_product_mapping_customer_code FOREIGN KEY (customer_code) REFERENCES customer (code);
ALTER TABLE product_mapping ADD CONSTRAINT fk_product_mapping_product_code_version FOREIGN KEY (product_code, version) REFERENCES product_version (product_code, version);
ALTER TABLE product_part ADD CONSTRAINT fk_product_part_product_code FOREIGN KEY (product_code) REFERENCES product (code);
ALTER TABLE product_part_bom ADD CONSTRAINT fk_product_part_bom_product_code_version FOREIGN KEY (product_code, version) REFERENCES product_version (product_code, version);
ALTER TABLE product_part_bom ADD CONSTRAINT fk_product_part_bom_product_code_part_code FOREIGN KEY (product_code, part_code) REFERENCES product_part (product_code, code);
ALTER TABLE product_assembly ADD CONSTRAINT fk_product_assembly_product_code_version FOREIGN KEY (product_code, version) REFERENCES product_version (product_code, version);
ALTER TABLE product_assembly_bom ADD CONSTRAINT fk_product_assembly_bom_assembly_id_product_code_version FOREIGN KEY (assembly_id, product_code, version) REFERENCES product_assembly (id, product_code, version);
ALTER TABLE product_assembly_bom ADD CONSTRAINT fk_product_assembly_bom_product_code_version_part_code_193078d3 FOREIGN KEY (product_code, version, part_code, usage_quantity) REFERENCES product_part_bom (product_code, version, part_code, usage_quantity);
ALTER TABLE product_assembly_bom ADD CONSTRAINT fk_product_assembly_bom_child_assembly_id_product_code_version FOREIGN KEY (child_assembly_id, product_code, version) REFERENCES product_assembly (id, product_code, version);
ALTER TABLE product_material ADD CONSTRAINT fk_product_material_product_code_version FOREIGN KEY (product_code, version) REFERENCES product_version (product_code, version);
ALTER TABLE product_material ADD CONSTRAINT fk_product_material_product_code_version_part_code FOREIGN KEY (product_code, version, part_code) REFERENCES product_part_bom (product_code, version, part_code);
ALTER TABLE product_material ADD CONSTRAINT fk_product_material_product_code_version_assembly_code FOREIGN KEY (product_code, version, assembly_code) REFERENCES product_assembly (product_code, version, code);
ALTER TABLE product_operation_node ADD CONSTRAINT fk_product_operation_node_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE product_operation_node ADD CONSTRAINT fk_product_operation_node_group_code_department_code FOREIGN KEY (group_code, department_code) REFERENCES "group" (code, department_code);
ALTER TABLE product_operation_node ADD CONSTRAINT fk_product_operation_node_workshop_code_department_code FOREIGN KEY (workshop_code, department_code) REFERENCES workshop (code, department_code);
ALTER TABLE product_route ADD CONSTRAINT fk_product_route_product_code_version_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
ALTER TABLE product_route_node ADD CONSTRAINT fk_product_route_node_route_id_product_code_version FOREIGN KEY (route_id, product_code, version) REFERENCES product_route (id, product_code, version);
ALTER TABLE product_route_node ADD CONSTRAINT fk_product_route_node_product_code_version_part_code FOREIGN KEY (product_code, version, part_code) REFERENCES product_part_bom (product_code, version, part_code);
ALTER TABLE product_route_node ADD CONSTRAINT fk_product_route_node_assembly_id_product_code_version FOREIGN KEY (assembly_id, product_code, version) REFERENCES product_assembly (id, product_code, version);
ALTER TABLE product_route_node ADD CONSTRAINT fk_product_route_node_operation_node_code FOREIGN KEY (operation_node_code) REFERENCES product_operation_node (code);
ALTER TABLE product_route_edge ADD CONSTRAINT fk_product_route_edge_route_id_source_node_code FOREIGN KEY (route_id, source_node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE product_route_edge ADD CONSTRAINT fk_product_route_edge_route_id_target_node_code FOREIGN KEY (route_id, target_node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE customer_order ADD CONSTRAINT fk_customer_order_customer_code FOREIGN KEY (customer_code) REFERENCES customer (code);
ALTER TABLE customer_order ADD CONSTRAINT fk_customer_order_closed_by FOREIGN KEY (closed_by) REFERENCES users (id);
ALTER TABLE customer_order ADD CONSTRAINT fk_customer_order_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE customer_order_item ADD CONSTRAINT fk_customer_order_item_order_no FOREIGN KEY (order_no) REFERENCES customer_order (no);
ALTER TABLE production_plan ADD CONSTRAINT fk_production_plan_published_by FOREIGN KEY (published_by) REFERENCES users (id);
ALTER TABLE production_plan ADD CONSTRAINT fk_production_plan_completed_by FOREIGN KEY (completed_by) REFERENCES users (id);
ALTER TABLE production_plan ADD CONSTRAINT fk_production_plan_cancelled_by FOREIGN KEY (cancelled_by) REFERENCES users (id);
ALTER TABLE production_plan ADD CONSTRAINT fk_production_plan_order_no FOREIGN KEY (order_no) REFERENCES customer_order (no);
ALTER TABLE production_plan ADD CONSTRAINT fk_production_plan_source FOREIGN KEY (source_plan_no, order_no) REFERENCES production_plan (no, order_no);
ALTER TABLE production_plan_item ADD CONSTRAINT fk_production_plan_item_source FOREIGN KEY (source_plan_item_id) REFERENCES production_plan_item (id);
ALTER TABLE production_plan ADD CONSTRAINT fk_production_plan_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE production_plan_item ADD CONSTRAINT fk_production_plan_item_plan_no_order_no FOREIGN KEY (plan_no, order_no) REFERENCES production_plan (no, order_no);
ALTER TABLE production_plan_item ADD CONSTRAINT fk_production_plan_item_order_item_id_order_no FOREIGN KEY (order_item_id, order_no) REFERENCES customer_order_item (id, order_no);
ALTER TABLE production_plan_item ADD CONSTRAINT fk_production_plan_item_product_code_version_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
ALTER TABLE stocking_plan ADD CONSTRAINT fk_stocking_plan_published_by FOREIGN KEY (published_by) REFERENCES users (id);
ALTER TABLE stocking_plan ADD CONSTRAINT fk_stocking_plan_completed_by FOREIGN KEY (completed_by) REFERENCES users (id);
ALTER TABLE stocking_plan ADD CONSTRAINT fk_stocking_plan_cancelled_by FOREIGN KEY (cancelled_by) REFERENCES users (id);
ALTER TABLE stocking_plan ADD CONSTRAINT fk_stocking_plan_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_plan_no FOREIGN KEY (plan_no) REFERENCES stocking_plan (no);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_product_code_version_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_route_id_product_code_version_edition FOREIGN KEY (route_id, product_code, version, edition) REFERENCES product_route (id, product_code, version, edition);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_product_code_version_part_code FOREIGN KEY (product_code, version, part_code) REFERENCES product_part_bom (product_code, version, part_code);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_route_id_first_node_code FOREIGN KEY (route_id, first_node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_route_id_entry_node_code FOREIGN KEY (route_id, entry_node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE stocking_plan_item ADD CONSTRAINT fk_stocking_plan_item_qc_node_code FOREIGN KEY (qc_node_code) REFERENCES product_operation_node (code);
ALTER TABLE process_set ADD CONSTRAINT fk_process_set_product_code FOREIGN KEY (product_code) REFERENCES product (code);
ALTER TABLE process_set ADD CONSTRAINT fk_process_set_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE process_set_member ADD CONSTRAINT fk_process_set_member_process_set_id FOREIGN KEY (process_set_id) REFERENCES process_set (id);
ALTER TABLE process_set_member ADD CONSTRAINT fk_process_set_member_process_code FOREIGN KEY (process_code) REFERENCES process (code);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_product_code_version_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_route_id_product_code_version_edition FOREIGN KEY (route_id, product_code, version, edition) REFERENCES product_route (id, product_code, version, edition);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_route_id_node_code_operation_node_code FOREIGN KEY (route_id, node_code, operation_node_code) REFERENCES product_route_node (route_id, code, operation_node_code);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_operation_node_code_department_code FOREIGN KEY (operation_node_code, department_code) REFERENCES product_operation_node (code, department_code);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_preparation_qc_node_code FOREIGN KEY (preparation_qc_node_code) REFERENCES product_operation_node (code);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_product_code_version_item_code_item_kind FOREIGN KEY (product_code, version, item_code, item_kind) REFERENCES product_material (product_code, version, item_code, item_kind);
ALTER TABLE operation_task ADD CONSTRAINT fk_operation_task_process_set_id_product_code FOREIGN KEY (process_set_id, product_code) REFERENCES process_set (id, product_code);
ALTER TABLE warehouse_bin ADD CONSTRAINT fk_warehouse_bin_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE stock ADD CONSTRAINT fk_stock_product_code_version_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
ALTER TABLE stock ADD CONSTRAINT fk_stock_product_code_version_item_code FOREIGN KEY (product_code, version, item_code) REFERENCES product_material (product_code, version, item_code);
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_route_id FOREIGN KEY (route_id) REFERENCES product_route (id);
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_freeze_task_id FOREIGN KEY (freeze_task_id) REFERENCES operation_task (id);
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_process_task_id FOREIGN KEY (process_task_id) REFERENCES operation_task (id);
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_route_id_entry_node_code FOREIGN KEY (route_id, entry_node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE stock_progress ADD CONSTRAINT fk_stock_progress_route_id_preparation_first_node_code FOREIGN KEY (route_id, preparation_first_node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE stock_progress_operation ADD CONSTRAINT fk_stock_progress_operation_progress_id_route_id FOREIGN KEY (progress_id, route_id) REFERENCES stock_progress (id, route_id);
ALTER TABLE stock_progress_operation ADD CONSTRAINT fk_stock_progress_operation_route_id_node_code FOREIGN KEY (route_id, node_code) REFERENCES product_route_node (route_id, code);
ALTER TABLE stock_progress_process ADD CONSTRAINT fk_stock_progress_process_progress_id_task_id FOREIGN KEY (progress_id, task_id) REFERENCES stock_progress (id, process_task_id);
ALTER TABLE stock_progress_process ADD CONSTRAINT fk_stock_progress_process_process_code FOREIGN KEY (process_code) REFERENCES process (code);
ALTER TABLE stock_in_operation ADD CONSTRAINT fk_stock_in_operation_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE stock_in_operation ADD CONSTRAINT fk_stock_in_operation_task_id FOREIGN KEY (task_id) REFERENCES operation_task (id);
ALTER TABLE stock_in_operation ADD CONSTRAINT fk_stock_in_operation_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE stock_in_operation ADD CONSTRAINT fk_stock_in_operation_progress_id_stock_id FOREIGN KEY (progress_id, stock_id) REFERENCES stock_progress (id, stock_id);
ALTER TABLE stock_in_operation ADD CONSTRAINT fk_stock_in_operation_processing_worker_code FOREIGN KEY (processing_worker_code) REFERENCES worker (code);
ALTER TABLE stock_in_operation ADD CONSTRAINT fk_stock_in_operation_inspection_worker_code FOREIGN KEY (inspection_worker_code) REFERENCES worker (code);
ALTER TABLE stock_in_warehouse ADD CONSTRAINT fk_stock_in_warehouse_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE stock_in_warehouse ADD CONSTRAINT fk_stock_in_warehouse_warehouse_code FOREIGN KEY (warehouse_code) REFERENCES warehouse_bin (code);
ALTER TABLE stock_in_warehouse ADD CONSTRAINT fk_stock_in_warehouse_progress_id_stock_id FOREIGN KEY (progress_id, stock_id) REFERENCES stock_progress (id, stock_id);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_task_id FOREIGN KEY (task_id) REFERENCES operation_task (id);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_process_set_id_process_code FOREIGN KEY (process_set_id, process_code) REFERENCES process_set_member (process_set_id, process_code);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_process_code FOREIGN KEY (process_code) REFERENCES process (code);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_worker_code FOREIGN KEY (worker_code) REFERENCES worker (code);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_output_stock_id FOREIGN KEY (output_stock_id) REFERENCES stock (id);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE assignment_item ADD CONSTRAINT fk_assignment_item_assignment_no FOREIGN KEY (assignment_no) REFERENCES assignment (no);
ALTER TABLE assignment_item ADD CONSTRAINT fk_assignment_item_source_stock_in_operation_id FOREIGN KEY (source_stock_in_operation_id) REFERENCES stock_in_operation (id);
ALTER TABLE repair ADD CONSTRAINT fk_repair_assignment_no FOREIGN KEY (assignment_no) REFERENCES assignment (no);
ALTER TABLE repair ADD CONSTRAINT fk_repair_source_inspection_result_no FOREIGN KEY (source_inspection_result_no) REFERENCES inspection_result (no);
ALTER TABLE repair ADD CONSTRAINT fk_repair_worker_code FOREIGN KEY (worker_code) REFERENCES worker (code);
ALTER TABLE repair ADD CONSTRAINT fk_repair_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE repair ADD CONSTRAINT fk_repair_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE repair_item ADD CONSTRAINT fk_repair_item_repair_no FOREIGN KEY (repair_no) REFERENCES repair (no);
ALTER TABLE repair_item ADD CONSTRAINT fk_repair_item_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE repair_item ADD CONSTRAINT fk_repair_item_source FOREIGN KEY (source_stock_in_operation_id) REFERENCES stock_in_operation (id);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_assignment_no FOREIGN KEY (assignment_no) REFERENCES assignment (no);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_repair_no_assignment_no FOREIGN KEY (repair_no, assignment_no) REFERENCES repair (no, assignment_no);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_prior_progress_id FOREIGN KEY (prior_progress_id) REFERENCES stock_progress (id);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_processing_record_no FOREIGN KEY (processing_record_no) REFERENCES processing_record (no);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_qc_task_id FOREIGN KEY (qc_task_id) REFERENCES operation_task (id);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_qc_node_code_qc_department_code_inspecti_f51d5dba FOREIGN KEY (qc_node_code, qc_department_code, inspection_workshop_code) REFERENCES product_operation_node (code, department_code, workshop_code);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_sent_ledger FOREIGN KEY (sent_ledger_no, sent_by, sent_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_received_by FOREIGN KEY (received_by) REFERENCES users (id);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_received_ledger FOREIGN KEY (received_ledger_no, received_by, received_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE quality_assignment ADD CONSTRAINT fk_quality_assignment_inspection_no FOREIGN KEY (inspection_no) REFERENCES inspection (no);
ALTER TABLE quality_assignment ADD CONSTRAINT fk_quality_assignment_inspector_worker_code FOREIGN KEY (inspector_worker_code) REFERENCES worker (code);
ALTER TABLE quality_assignment ADD CONSTRAINT fk_quality_assignment_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE quality_assignment ADD CONSTRAINT fk_quality_assignment_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_processing_record_no FOREIGN KEY (processing_record_no) REFERENCES processing_record (no);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_quality_assignment_no FOREIGN KEY (quality_assignment_no) REFERENCES quality_assignment (no);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE inspection_result_output ADD CONSTRAINT fk_inspection_result_output_inspection_result_no FOREIGN KEY (inspection_result_no) REFERENCES inspection_result (no);
ALTER TABLE inspection_result_output ADD CONSTRAINT fk_inspection_result_output_ledger_line_id FOREIGN KEY (ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE material_request ADD CONSTRAINT fk_material_request_warehouse_code FOREIGN KEY (warehouse_code) REFERENCES warehouse_bin (code);
ALTER TABLE material_request ADD CONSTRAINT fk_material_request_target_task_id FOREIGN KEY (target_task_id) REFERENCES operation_task (id);
ALTER TABLE material_request ADD CONSTRAINT fk_material_request_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE material_request ADD CONSTRAINT fk_material_request_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE material_request_item ADD CONSTRAINT fk_material_request_item_request_no FOREIGN KEY (request_no) REFERENCES material_request (no);
ALTER TABLE material_request_item ADD CONSTRAINT fk_material_request_item_stock_in_warehouse_id FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse (id);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_request_no FOREIGN KEY (request_no) REFERENCES material_request (no);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_from_department_code FOREIGN KEY (from_department_code) REFERENCES department (code);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_to_department_code FOREIGN KEY (to_department_code) REFERENCES department (code);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_sent_ledger FOREIGN KEY (sent_ledger_no, sent_by, sent_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_received_by FOREIGN KEY (received_by) REFERENCES users (id);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_received_ledger_no_received_by_received_at FOREIGN KEY (received_ledger_no, received_by, received_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_move_no FOREIGN KEY (move_no) REFERENCES material_move (no);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_source_stock_in_operation_id_stock_id FOREIGN KEY (source_stock_in_operation_id, stock_id) REFERENCES stock_in_operation (id, stock_id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_source_stock_in_warehouse_id_stock_id FOREIGN KEY (source_stock_in_warehouse_id, stock_id) REFERENCES stock_in_warehouse (id, stock_id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_target_task_id FOREIGN KEY (target_task_id) REFERENCES operation_task (id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_target_warehouse_code FOREIGN KEY (target_warehouse_code) REFERENCES warehouse_bin (code);
ALTER TABLE material_move_line ADD CONSTRAINT fk_move_line_target_stock FOREIGN KEY (target_stock_id) REFERENCES stock (id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_move_line_target_progress_stock FOREIGN KEY (target_progress_id, target_stock_id) REFERENCES stock_progress (id, stock_id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_request_item_id FOREIGN KEY (request_item_id) REFERENCES material_request_item (id);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_inspection_result_no FOREIGN KEY (inspection_result_no) REFERENCES inspection_result (no);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_order_no_customer_code FOREIGN KEY (order_no, customer_code) REFERENCES customer_order (no, customer_code);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_confirmed_by FOREIGN KEY (confirmed_by) REFERENCES users (id);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_dispatched_by FOREIGN KEY (dispatched_by) REFERENCES users (id);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_created_by FOREIGN KEY (created_by) REFERENCES users (id);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_created_ledger_no_created_by_created_at FOREIGN KEY (created_ledger_no, created_by, created_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_confirmed_ledger_no_confirmed_by_confirmed_at FOREIGN KEY (confirmed_ledger_no, confirmed_by, confirmed_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_dispatched_ledger_no_dispatched_by_d_1c1f8a10 FOREIGN KEY (dispatched_ledger_no, dispatched_by, dispatched_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE sales_shipment_item ADD CONSTRAINT fk_sales_shipment_item_shipment_no_order_no FOREIGN KEY (shipment_no, order_no) REFERENCES sales_shipment (no, order_no);
ALTER TABLE sales_shipment_item ADD CONSTRAINT fk_sales_shipment_item_order_item_id_order_no FOREIGN KEY (order_item_id, order_no) REFERENCES customer_order_item (id, order_no);
ALTER TABLE sales_shipment_item ADD CONSTRAINT fk_sales_shipment_item_product FOREIGN KEY (product_code) REFERENCES product (code);
ALTER TABLE sales_shipment_line ADD CONSTRAINT fk_sales_shipment_line_product FOREIGN KEY (shipment_no, order_item_id, product_code) REFERENCES sales_shipment_item (shipment_no, order_item_id, product_code);
ALTER TABLE sales_shipment_line ADD CONSTRAINT fk_sales_shipment_line_edition FOREIGN KEY (product_code, version, edition) REFERENCES product_edition (product_code, version, edition);
ALTER TABLE sales_shipment_line ADD CONSTRAINT fk_sales_shipment_line_stock_in_warehouse_id FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse (id);
ALTER TABLE operation_ledger ADD CONSTRAINT fk_operation_ledger_actor_id FOREIGN KEY (actor_id) REFERENCES users (id);
ALTER TABLE operation_ledger ADD CONSTRAINT fk_operation_ledger_department_code FOREIGN KEY (department_code) REFERENCES department (code);
ALTER TABLE operation_ledger_line ADD CONSTRAINT fk_operation_ledger_line_ledger_no FOREIGN KEY (ledger_no) REFERENCES operation_ledger (no) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE operation_ledger_line ADD CONSTRAINT fk_operation_ledger_line_stock_in_operation_id FOREIGN KEY (stock_in_operation_id) REFERENCES stock_in_operation (id);
ALTER TABLE operation_ledger_line ADD CONSTRAINT fk_operation_ledger_line_stock_in_warehouse_id FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse (id);
ALTER TABLE operation_ledger_line ADD CONSTRAINT fk_operation_ledger_line_order_item_id FOREIGN KEY (order_item_id) REFERENCES customer_order_item (id);
ALTER TABLE material_stock_consumption ADD CONSTRAINT fk_material_stock_consumption_source_ledger_line_id FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE material_stock_consumption ADD CONSTRAINT fk_material_stock_consumption_consumer_ledger_line_id FOREIGN KEY (consumer_ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE material_stock_consumption ADD CONSTRAINT fk_material_stock_consumption_output_ledger_line_id FOREIGN KEY (output_ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE stock_source_balance ADD CONSTRAINT fk_stock_source_balance_source_ledger_line_id FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE stock_source_balance ADD CONSTRAINT fk_stock_source_balance_stock_in_operation_id FOREIGN KEY (stock_in_operation_id) REFERENCES stock_in_operation (id);
ALTER TABLE stock_source_balance ADD CONSTRAINT fk_stock_source_balance_stock_in_warehouse_id FOREIGN KEY (stock_in_warehouse_id) REFERENCES stock_in_warehouse (id);
ALTER TABLE repair_source ADD CONSTRAINT fk_repair_source_repair_no FOREIGN KEY (repair_no) REFERENCES repair (no);
ALTER TABLE repair_source ADD CONSTRAINT fk_repair_source_source_stock_in_operation_id FOREIGN KEY (source_stock_in_operation_id) REFERENCES stock_in_operation (id);


CREATE VIEW user_operation_node AS
SELECT DISTINCT u.id AS user_id, n.code AS operation_node_code, u.department_code
FROM users u
JOIN user_scope s ON s.user_id = u.id
JOIN product_operation_node n ON n.department_code = u.department_code
WHERE (s.scope_type = 'department' AND s.scope_code = u.department_code)
   OR (s.scope_type = 'operation' AND s.scope_code = n.code)
   OR (s.scope_type = 'warehouse' AND u.department_code = 'warehouse'
       AND EXISTS (SELECT 1 FROM warehouse_bin b WHERE b.code = s.scope_code AND b.department_code = u.department_code))
   OR (s.scope_type = 'workshop' AND EXISTS (
       SELECT 1 FROM workshop w
       WHERE w.enabled AND w.code = s.scope_code AND w.department_code = u.department_code
         AND (n.group_code IS NULL OR n.group_code = w.group_code)
         AND (n.workshop_code IS NULL OR n.workshop_code = w.code)
   ));

CREATE VIEW user_workshop AS
SELECT DISTINCT u.id AS user_id, w.code AS workshop_code, u.department_code
FROM users u
JOIN user_scope s ON s.user_id = u.id
JOIN workshop w ON w.department_code = u.department_code AND w.enabled
WHERE (s.scope_type = 'department' AND s.scope_code = u.department_code)
   OR (s.scope_type = 'workshop' AND s.scope_code = w.code)
   OR (s.scope_type = 'operation' AND EXISTS (
       SELECT 1 FROM product_operation_node n
       WHERE n.code = s.scope_code AND n.department_code = u.department_code
         AND (n.group_code IS NULL OR n.group_code = w.group_code)
         AND (n.workshop_code IS NULL OR n.workshop_code = w.code)
   ));
ALTER TABLE repair ADD CONSTRAINT fk_repair_task_id FOREIGN KEY (task_id) REFERENCES operation_task (id);
ALTER TABLE repair ADD CONSTRAINT fk_repair_process_code FOREIGN KEY (process_code) REFERENCES process (code);
ALTER TABLE repair ADD CONSTRAINT fk_repair_output_stock_id FOREIGN KEY (output_stock_id) REFERENCES stock (id);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_repair_no FOREIGN KEY (repair_no) REFERENCES repair (no);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_task_id FOREIGN KEY (task_id) REFERENCES operation_task (id);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_task_id FOREIGN KEY (task_id) REFERENCES operation_task (id);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_stock_id FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_inspection_no FOREIGN KEY (inspection_no) REFERENCES inspection (no);
ALTER TABLE inspection_source ADD CONSTRAINT fk_inspection_source_inspection_no FOREIGN KEY (inspection_no) REFERENCES inspection (no);
ALTER TABLE inspection_source ADD CONSTRAINT fk_inspection_source_source_ledger_line_id FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE inspection_source ADD CONSTRAINT fk_inspection_source_stock_in_operation_id FOREIGN KEY (stock_in_operation_id) REFERENCES stock_in_operation (id);

ALTER TABLE operation_reversal ADD CONSTRAINT fk_operation_reversal_original FOREIGN KEY (original_ledger_no) REFERENCES operation_ledger (no);
ALTER TABLE operation_reversal ADD CONSTRAINT fk_operation_reversal_ledger FOREIGN KEY (reversal_ledger_no, operator_id, reversed_at) REFERENCES operation_ledger (no, actor_id, operated_at) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE assignment ADD CONSTRAINT fk_assignment_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE repair ADD CONSTRAINT fk_repair_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE processing_record ADD CONSTRAINT fk_processing_record_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE inspection ADD CONSTRAINT fk_inspection_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE quality_assignment ADD CONSTRAINT fk_quality_assignment_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE inspection_result ADD CONSTRAINT fk_inspection_result_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE material_request ADD CONSTRAINT fk_material_request_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE material_move ADD CONSTRAINT fk_material_move_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE material_move_line ADD CONSTRAINT fk_material_move_line_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);
ALTER TABLE sales_shipment ADD CONSTRAINT fk_sales_shipment_reversed_by FOREIGN KEY (reversed_by) REFERENCES operation_reversal (reversal_ledger_no);

ALTER TABLE stock_in_document ADD CONSTRAINT fk_document_creation FOREIGN KEY (created_ledger_no) REFERENCES operation_ledger (no) DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE stock_in_document ADD CONSTRAINT fk_document_stock FOREIGN KEY (stock_id) REFERENCES stock (id);
ALTER TABLE stock_in_document_item ADD CONSTRAINT fk_document_item_move FOREIGN KEY (move_line_id) REFERENCES material_move_line (id);
ALTER TABLE stock_in_document_item ADD CONSTRAINT fk_document_item_inspection FOREIGN KEY (inspection_no) REFERENCES inspection (no);
ALTER TABLE stock_in_document_item ADD CONSTRAINT fk_document_item_source FOREIGN KEY (source_ledger_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE stock_in_document_item ADD CONSTRAINT fk_document_item_balance FOREIGN KEY (stock_in_document_id) REFERENCES stock_in_document (id);
ALTER TABLE stock_in_document_item ADD CONSTRAINT fk_document_item_credit FOREIGN KEY (credit_line_id) REFERENCES operation_ledger_line (id);
ALTER TABLE operation_ledger_line ADD CONSTRAINT fk_ledger_document FOREIGN KEY (stock_in_document_id) REFERENCES stock_in_document (id);
ALTER TABLE operation_ledger_line ADD CONSTRAINT fk_receipt_item FOREIGN KEY (receipt_item_id) REFERENCES stock_in_document_item (id);
ALTER TABLE stock_source_balance ADD CONSTRAINT fk_source_document FOREIGN KEY (stock_in_document_id) REFERENCES stock_in_document (id);
