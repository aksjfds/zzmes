import { kindLabels } from './materialStatus'

export const documentKinds = {
  production_plan: '生产计划', stocking_plan: '备料计划', assignment: '派工单', repair: '返修单',
  processing_record: '加工记录', inspection: '送检单', quality_assignment: '派检单', inspection_result: '检验结果单',
  material_request: '领料申请单', material_move: '物料单据', sales_shipment: '销售出库单',
}
export type DocumentKind = keyof typeof documentKinds
export function assignmentLabel(scope: unknown) {
  return scope === 'outsource' || scope === 'OP-OUTSOURCE' ? '委外单' : documentKinds.assignment
}

export function ledgerDocumentLabel(row: Pick<LedgerRow, 'record_kind' | 'department_code'>) {
  return row.record_kind === 'assignment' ? assignmentLabel(row.department_code) : ledgerKinds[row.record_kind]
}

export const ledgerKinds = { ...documentKinds, customer_order: '客户订单', stock_adjustment: '库存调整', manual_stock: '登记入库', warehouse_transfer: '库存转仓', purchase_receipt: '外购入库', stamp_input: '冲压投料', test_opening: '测试期初' } as const
const actions: Record<string, string> = {
  order_create: '创建订单',
  operation_reverse: '撤回操作', document_send: '发出单据', document_stock_opening: '在单物料转入', document_cancel: '取消单据',
  manual_stock: '登记入库', warehouse_transfer: '库存转仓', purchase_receipt: '外购入库',
  stamp_input: '生产投料', stamp_output: '冲压出料', stamp_reinspect: '冲压复检',
  execution_complete: '加工结算', freeze_transfer: '冻结转仓',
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
  stock_in_document_id: number | null; order_item_id: number | null; receipt_item_id: number | null
  receipt_lost_quantity: number; quantity_delta: number; delivered_quantity_delta: number
}
export type MaterialEdge = {
  id: number; source_ledger_line_id: number; consumer_ledger_line_id: number; output_ledger_line_id: number | null; quantity: number
}
export type DocumentData = {
  kind: DocumentKind; no: string; header: Record<string, unknown>; context: Record<string, unknown>
  sections: Record<string, Record<string, unknown>[]>; events: Operation[]
}

export type LedgerRow = Operation & {
  routes: string[]
  can_reverse: boolean
  quantity: number | null
  move_type: string | null
  materials: {
    plan_no: string | null
    product_code: string; finishing_code: string; version: string; product_name: string | null
    item_code: string; item_name: string | null; quantity: number | null
  }[]
}

type Flow = {
  source_bin: string | null
  source_operation: string | null; target_operation: string | null
}
export type LedgerContext = Flow & {
  purchase_no: string | null; purchased: number | null; received: number | null; accepted: number | null
  returned: number | null; warehouse_code: string | null; warehouse_name: string | null; note: string | null
  source: string | null; destination: string | null
  process: string | null; worker: string | null; inspector: string | null
  request_no: string | null; inspection_no: string | null; settlement_no: string | null; processing_no: string | null
  passed: number | null; repair: number | null; scrap: number | null; lost: number | null
  flows: (Flow & { target_bin: string | null; item_code: string; quantity: number })[]
}

const moveLabels = { ...kindLabels, operation_transfer: '移料', requisition: '领料' }
const handoffActions = new Set(['document_send', 'inspection_receive', 'material_move_receive', 'qc_direct_transfer_receive'])
const stages: Record<string, string> = {
  document_cancel: '取消', material_move_inbound_create: '开单', qc_direct_transfer_create: '开单',
}

function movementTypes(action: string) {
  switch (action) {
    case 'material_move_inbound_create': return ['warehouse_in', 'scrap_in']
    case 'qc_direct_transfer_create': return ['return_transfer']
    case 'document_cancel': return Object.keys(moveLabels)
    default: return []
  }
}

function moveLabel(kind: string, department: string | null) {
  if (kind === 'requisition' && department === 'warehouse') return '发料'
  return moveLabels[kind as keyof typeof moveLabels]
}

export function actionLabel(row: Pick<LedgerRow, 'action_kind' | 'record_kind' | 'move_type' | 'department_code'>) {
  if (row.action_kind === 'plan_create') return '创建' + ledgerKinds[row.record_kind]
  if (row.action_kind === 'material_move_requisition_create' && row.department_code === 'warehouse') return '发料开单'
  const kind = row.record_kind === 'inspection' ? 'inspection' : row.move_type
  const label = kind && moveLabel(kind, row.department_code)
  if (label && handoffActions.has(row.action_kind)) return label
  const stage = stages[row.action_kind]
  return label && stage ? label + stage : operationLabel(row.action_kind)
}

type ActionOption = { label: string; filters: { action_kind: string; move_type?: string; record_kind?: string } | { handoff_only: true; move_type: string } }
export function ledgerActionOptions(department: string | null, role?: string) {
  const options = new Map<string, ActionOption>()
  if (role === 'business') {
    for (const action_kind of ['order_create', 'sales_shipment_create', 'operation_reverse']) {
      options.set(action_kind, { label: operationLabel(action_kind), filters: { action_kind } })
    }
    return options
  }
  for (const move_type of Object.keys(moveLabels)) {
    options.set('handoff/' + move_type, {
      label: moveLabel(move_type, department), filters: { handoff_only: true, move_type },
    })
  }
  for (const action_kind of Object.keys(actions)) {
    if (action_kind === 'order_create' && role !== 'planner') continue
    if (action_kind === 'plan_create') {
      if (role === 'planner') {
        for (const record_kind of ['production_plan', 'stocking_plan'] as const) {
          options.set(action_kind + '/' + record_kind, {
            label: '创建' + ledgerKinds[record_kind], filters: { action_kind, record_kind },
          })
        }
      }
      continue
    }
    if (action_kind === 'warehouse_transfer' && department && department !== 'warehouse') continue
    if (handoffActions.has(action_kind)) continue
    const types = movementTypes(action_kind)
    for (const move_type of types.length ? types : [null]) {
      const record_kind = move_type === 'inspection' ? 'inspection' : 'material_move'
      options.set(move_type ? action_kind + '/' + move_type : action_kind, {
        label: actionLabel({ action_kind, move_type, record_kind, department_code: department }),
        filters: move_type ? { action_kind, move_type } : { action_kind },
      })
    }
  }
  return options
}
