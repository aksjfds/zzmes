import { kindLabels } from '../materialStatus'

export const documentKinds = {
  production_plan: '生产计划', stocking_plan: '备料计划', assignment: '派工单', repair: '返修单',
  processing_record: '加工记录', inspection: '送检单', quality_assignment: '派检单', inspection_result: '检验结果单',
  material_request: '领料申请单', material_move: '物料单据', sales_shipment: '销售出库单',
}
export type DocumentKind = keyof typeof documentKinds
export const ledgerKinds = { ...documentKinds, stamp_input: '冲压投料', test_opening: '测试期初' } as const
const actions: Record<string, string> = {
  operation_reverse: '撤回操作', document_send: '发出单据', document_cancel: '取消单据',
  stamp_input: '生产投料',
  execution_complete: '加工结算',
  assignment_create: '派工', direct_result_record: '录入', inspection_receive: '送检接收',
  inspection_result_record: '录入结果', inspection_send: '送检开单', quality_assignment_create: '派检',
  material_move_inbound_create: '入库开单', material_move_internal_create: '移料开单',
  material_move_receive: '物料接收', material_move_requisition_create: '领料开单',
  material_request_create: '申请领料', plan_complete: '完成计划', plan_create: '创建计划', plan_edit: '编辑计划',
  plan_withdraw: '撤回计划', plan_cancel: '取消计划', plan_freeze: '冻结', plan_process_set: '配置工艺', plan_publish: '发布计划',
  plan_schedule: '安排生产', plan_unfreeze: '解冻', qc_direct_transfer_create: '回料开单',
  qc_direct_transfer_receive: '回料接收', repair_create: '返修派工',
  sales_shipment_confirm: '确认出库', sales_shipment_create: '销售开单', sales_shipment_dispatch: '登记发货',
  test_opening: '测试期初',
}
export function operationLabel(action: string) {
  return actions[action] ?? action
}

export type Operation = {
  original_ledger_no?: string | null
  reversal_ledger_no?: string | null
  reversal_reason?: string | null
  reversal_blocked_reason?: string | null
  no: string
  record_kind: keyof typeof ledgerKinds
  record_no: string
  receipt_note: string | null
  action_kind: string
  department_code: string | null
  actor_id: number
  actor_name: string | null
  operated_at: string
}
export type Line = {
  id: number; line_no: number; stock_in_operation_id: number | null; stock_in_warehouse_id: number | null
  stock_in_transit_id: number | null; order_item_id: number | null; reservation_id: number | null
  receipt_lost_quantity: number; quantity_delta: number; reserved_quantity_delta: number; delivered_quantity_delta: number
}
export type MaterialEdge = {
  id: number; source_ledger_line_id: number; consumer_ledger_line_id: number; output_ledger_line_id: number | null; quantity: number
}
export type DocumentData = {
  kind: DocumentKind; no: string; header: Record<string, unknown>; context: Record<string, unknown>
  sections: Record<string, Record<string, unknown>[]>; events: Operation[]
}

export type LedgerRow = Operation & {
  can_reverse: boolean
  quantity: number | null
  move_type: string | null
  materials: { plan_no: string | null; product_code: string; item_code: string; item_name: string | null; quantity: number | null }[]
}

type Flow = {
  source_bin: string | null
  source_operation: string | null; target_operation: string | null
}
export type LedgerContext = Flow & {
  source: string | null; destination: string | null
  process: string | null; worker: string | null; inspector: string | null
  request_no: string | null; inspection_no: string | null; settlement_no: string | null; processing_no: string | null
  passed: number | null; repair: number | null; scrap: number | null; lost: number | null
  flows: (Flow & { target_bin: string | null; item_code: string; quantity: number })[]
}

const moveLabels = { ...kindLabels, operation_transfer: '移料', requisition: '领料' }
const stages: Record<string, string> = {
  document_send: '发出', document_cancel: '取消', material_move_receive: '接收',
  qc_direct_transfer_receive: '接收', material_move_inbound_create: '开单', qc_direct_transfer_create: '开单',
}

function movementTypes(action: string) {
  switch (action) {
    case 'material_move_inbound_create': return ['warehouse_in', 'scrap_in']
    case 'qc_direct_transfer_create':
    case 'qc_direct_transfer_receive': return ['passed_transfer', 'repair_transfer']
    case 'material_move_receive': return ['operation_transfer', 'requisition', 'warehouse_in', 'scrap_in']
    case 'document_send':
    case 'document_cancel': return Object.keys(moveLabels)
    default: return []
  }
}

export function actionLabel(row: Pick<LedgerRow, 'action_kind' | 'record_kind' | 'move_type'>) {
  const kind = row.record_kind === 'inspection' ? 'inspection' : row.move_type
  const stage = stages[row.action_kind]
  return kind && stage ? moveLabels[kind as keyof typeof moveLabels] + stage : operationLabel(row.action_kind)
}

type ActionOption = { label: string; filters: { action_kind: string; move_type?: string } }
export const actionOptions = new Map<string, ActionOption>()
for (const [action_kind, label] of Object.entries(actions)) {
  const types = movementTypes(action_kind)
  if (!types.length) actionOptions.set(action_kind, { label, filters: { action_kind } })
  for (const move_type of types) {
    actionOptions.set(action_kind + '/' + move_type, {
      label: actionLabel({ action_kind, move_type, record_kind: move_type === 'inspection' ? 'inspection' : 'material_move' }),
      filters: { action_kind, move_type },
    })
  }
}
