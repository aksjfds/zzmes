import { service } from '@/api/request'

export type WarehouseStock = {
  stock_in_warehouse_id: number
  warehouse_name: string
  item_name: string
  quality_status: string
  quantity: number
  reserved_quantity: number
  warehouse_code: string
  item_code: string
  product_code: string
  version: string
  edition: string
  available_quantity: number
  entry_point_code: string | null
  completed_operations: string[]
}
export type RequestTask = {
  id: number; plan_no: string; product_code: string; version: string; edition: string
  item_code: string; item_name: string; operation_node_code: string; occurrence: number; due_date: string | null
}
export type RequestItem = {
  product_name: string; product_code: string; version: string; edition: string
  item_name: string; item_code: string; id: number; stock_in_warehouse_id: number; quantity: number
}
export type MaterialRequest = {
  move_state: MaterialDocument['state'] | null
  department_code: string
  warehouse_name: string
  created_at: string
  no: string; plan_no: string; operation_node_code: string; warehouse_code: string; target_task_id: number; move_no: string | null; items: RequestItem[]
}
export type Source = {
  inbound_no: string | null
  inbound_quantity: number | null
  received_at: string; source_ledger_line_id: number; quantity: number; reserved_quantity: number; available_quantity: number
}
export type QualityMaterial = {
  id: number
  plan_nos: string[]
  result_nos: string[]
  result_type: 'passed' | 'scrap'
  product_code: string
  version: string
  edition: string
  item_code: string
  item_name: string
  quantity: number
}

export type MaterialDocument = {
  no: string
  issuer_name: string | null
  receiver_name: string | null
  worker_name: string | null
  document_type: 'requisition' | 'operation_transfer' | 'warehouse_in' | 'scrap_in' | 'inspection' | 'passed_transfer' | 'repair_transfer'
  state: 'unsent' | 'pending' | 'confirmed' | 'cancelled'
  inspection_type: 'main' | 'process' | null
  can_send: boolean
  sent_at: string | null
  can_confirm: boolean
  can_cancel: boolean
  qc_node_code: string | null
  process_name: string | null
  created_at: string
  assignment_no: string | null
  received_at: string | null
  receipt_note: string | null
  request_no: string | null
  from_department_code: string
  to_department_code: string
  lines: {
    product_code: string; version: string; edition: string
    product_name: string | null; item_name: string | null; plan_no: string | null
    source_operation: string | null; target_operation: string | null; result_qc: string | null
    source_bin: string | null; target_bin: string | null
    item_code: string; stock_id: number; target_stock_id: number; target_task_id: number | null; target_warehouse_code: string | null
    inspection_result_no: string | null; quantity: number; received_quantity: number | null; line_no: number }[]
}
export type Inbound = { entry_point_code: string | null; target_item_code: string; warehouse_codes: string[] }
export type TransferMaterial = {
  item_code: string
  item_name: string
  transfer_targets: Transfer[]
  transfer_batches: { result_no: string; quantity: number }[]
}
export type Transfer = { task_id: number; node_code: string; item_code: string; operation_node_code: string }
export type Bin = { code: string; name: string; department_code: string }
export type MaterialResult = { data: { record_no: string; state: string; quantity: number } }

export async function readRows<T>(path: string, params: object = {}, signal?: AbortSignal) {
  return (await service.get<{ data: T[]; total?: number | null; next_after_id?: number | null; next_before_no?: string | null; next_cursor?: string | null }>(
    path, { params, signal },
  )).data
}

export async function warehouseSources(stockId: number, path: '/warehouse-stock/sources' | '/sales-shipments/sources' = '/warehouse-stock/sources') {
  const rows: Source[] = []
  let after_id = 0
  do {
    const result = await readRows<Source>(path, { stock_in_warehouse_id: stockId, after_id, limit: 200 })
    rows.push(...result.data.filter(row => row.available_quantity > 0))
    if (!result.next_after_id) break
    if (result.next_after_id <= after_id) throw new Error('来源游标异常')
    after_id = result.next_after_id
  } while (true)
  return rows
}
