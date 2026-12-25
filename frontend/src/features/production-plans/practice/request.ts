import { createPracticeApi } from '@/api/practice'
import type { MaterialRequest, MaterialResult, RequestTask, WarehouseStock } from '../api/materials'

export type RequestProgress = { open: boolean; task?: number; warehouse: string; quantity?: number; selected: boolean }

export function requestScenario(department: string, operation: string) {
  const reclaim = department === 'stamp'
  const semi = reclaim || department === 'assembly' || department === 'outsource'
  const bins = [{ code: 'WH-01', name: '胚料仓' }, { code: 'WH-03', name: '半成品仓' }]
  const bin = bins[semi ? 1 : 0]!
  const product = { product_code: 'Z8739', version: 'B', edition: '01', product_name: '金属扣' }
  const item = { item_code: 'Z8739-01', item_name: '主体' }
  const task: RequestTask = {
    ...product, ...item, id: 1, plan_no: 'P-001', operation_node_code: operation,
    occurrence: 1, due_date: null, frozen: false,
  }
  if (department === 'assembly') Object.assign(task, { item_name: '金属扣', item_code: 'Z8739' })
  const tasks = [task, { ...task, id: 2, plan_no: 'P-002' }]
  const stock: WarehouseStock & { request_remaining: number } = {
    ...product, ...item, warehouse_name: bin.name, warehouse_code: bin.code, quantity: 120,
    request_remaining: 80, stock_in_warehouse_id: 1, quality_status: 'passed',
    freeze_task_id: reclaim ? task.id : null, entry_point_code: null,
    completed_operations: [], completed_operation_names: [], completed_process_names: [],
  }
  const amount = 50
  const records: MaterialRequest[] = []
  const api = createPracticeApi({
    '/material-requests': () => records,
    '/material-requests/task-options': ({ keyword }) => tasks.filter(row =>
      [row.plan_no, row.item_name, row.item_code, row.product_code].join(' ').toLowerCase().includes(String(keyword ?? '').toLowerCase())),
    '/warehouse-stock/bins': () => bins,
    '/material-requests/stock-options': params =>
      params.task_id === task.id && params.warehouse_code === bin.code ? [stock] : [],
  }, {
    'post /material-requests': body => {
      const data = body as { target_task_id: number; warehouse_code: string; items: { stock_in_warehouse_id: number; quantity: number }[] }
      const line = data.items[0]
      if (records.length || data.target_task_id !== task.id || data.warehouse_code !== bin.code ||
        data.items.length !== 1 || line?.stock_in_warehouse_id !== stock.stock_in_warehouse_id || line.quantity !== amount) {
        throw new Error('请核对练习要求')
      }
      const no = 'DEMO-001'
      records.push({
        no, target_task_id: task.id, plan_no: task.plan_no, department_code: department,
        operation_node_code: operation, warehouse_code: bin.code, warehouse_name: bin.name,
        created_at: new Date().toISOString(), move_no: null, move_state: null,
        can_issue: false, frozen: false, cancel_ledger_no: null, items: [{ ...stock, id: 1, quantity: amount }],
      })
      return { data: { record_no: no, quantity: amount, state: 'pending' } } satisfies MaterialResult
    },
  })
  return { api, task, bin, amount, item, reclaim }
}
