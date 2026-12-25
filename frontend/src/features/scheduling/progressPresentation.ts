import { operationName } from '@/features/engineering'
import { type ProgressItem, type ProgressTask } from '@/features/planning'

export function quantityPercentage(quantity: number, target: number): number {
  const count = BigInt(quantity), goal = BigInt(target)
  if (goal <= 0n) return 0
  const bounded = count < 0n ? 0n : count > goal ? goal : count
  return Number(bounded * 10000n / goal) / 100
}


type RouteStep = {
  key: string
  task?: ProgressTask
  name: string
  target: number
  next: string[]
  quantity: number
  label: string
  received: boolean
}
export type MaterialRoute = { code: string; name: string; target: number; steps: RouteStep[] }

function orderedTasks(tasks: ProgressTask[]) {
  const byId = new Map(tasks.map(task => [task.id, task]))
  const incoming = new Map(tasks.map(task => [task.id, 0]))
  for (const task of tasks) {
    for (const id of task.downstream_task_ids) incoming.set(id, (incoming.get(id) ?? 0) + 1)
  }
  const ordered = tasks.filter(task => !incoming.get(task.id))
  for (const task of ordered) {
    for (const id of task.downstream_task_ids) {
      const child = byId.get(id)
      if (!child) throw new Error('生产路线缺少下游任务')
      incoming.set(id, incoming.get(id)! - 1)
      if (!incoming.get(id)) ordered.push(child)
    }
  }
  if (ordered.length !== tasks.length) throw new Error('生产路线存在循环')
  return ordered
}

export function materialRoutes(item: ProgressItem) {
  const routes = new Map<string, MaterialRoute>()
  const tasks = orderedTasks(item.tasks)
  // 分支汇入同一个入库节点时，放在最后一个前驱之后，合并该物料的实收。
  const entryKey = (task: ProgressTask, code: string) => JSON.stringify([task.item_code, code])
  const lastSource = new Map<string, number>()
  for (const task of tasks) {
    for (const entry of task.entries) lastSource.set(entryKey(task, entry.code), task.id)
  }
  for (const task of tasks) {
    const route: MaterialRoute = routes.get(task.item_code) ?? {
      code: task.item_code, name: task.item_name, target: task.task_quantity, steps: [],
    }
    routes.set(route.code, route)
    const quality = task.department_code === 'qc'
    const viaEntry = new Set(task.entries.flatMap(entry => entry.downstream_task_ids))
    const next = task.downstream_task_ids.filter(id => !viaEntry.has(id)).map(String)
    const entries: RouteStep[] = task.entries.map(entry => ({
      key: entryKey(task, entry.code),
      name: entry.finished ? '成品入库' : '入库',
      next: entry.downstream_task_ids.map(String),
      target: task.task_quantity,
      quantity: item.warehouse_receipts.filter(row => row.entry_point_code === entry.code
        && row.source_item_code === task.item_code)
        .reduce((sum, row) => sum + row.quantity, 0),
      label: entry.finished ? '入仓' : '入库',
      received: false,
    }))
    route.steps.push({
      key: String(task.id), task, name: operationName(task.operation_node_code),
      next: [...next, ...entries.map(entry => entry.key)], target: task.task_quantity,
      quantity: quality ? task.metrics.passed_quantity : task.metrics.completed_quantity,
      label: quality ? '合格' : '完成',
      received: task.material_flows.some(flow => flow.received_quantity > 0),
    }, ...entries.filter(entry => lastSource.get(entry.key) === task.id))
  }
  return [...routes.values()]
}

export function stepProgress(step: RouteStep) {
  const { quantity, label } = step
  const percentage = quantityPercentage(quantity, step.target)
  const tone = percentage >= 100 ? 'complete' : quantity || step.received ? 'active' : 'pending'
  const status = tone === 'complete' ? '达到目标' : tone === 'active' ? '进行中' : '未登记'
  return { quantity, label, percentage, tone, status }
}
