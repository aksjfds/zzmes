import type { UserProfile } from '@/shared/types/auth'
import { operationName } from '@/features/engineering'
import { ADMIN_ACCOUNTS } from '@/app/permission/constants'
import { orders, planning, products } from './office'
import { production } from './production'
import { quality, receiving, warehouse } from './logistics'
import { input, stock, work, type Lesson, type Add } from './model'
export { default as LessonPractice } from './LessonPractice.vue'

export function lessonsFor(user: UserProfile | null): Lesson[] {
  if (!user || user.role === 'system_admin' || user.is_system || user.permissions.includes(ADMIN_ACCOUNTS)) return []
  const list: Lesson[] = []
  const add: Add = (permission, lesson, requires = []) => {
    if ((permission.startsWith('engineering:') || permission === 'customer:add') && !user.permissions.includes('engineering:product:view')) return
    if (permission.startsWith('order:') && permission !== 'order:progress' && !user.permissions.includes('order:view')) return
    if ([permission,...requires].every(code => user.permissions.includes(code)))
      list.push({ ...lesson, id: permission + '/' + lesson.title })
  }
  const dept = user.department_code ?? ''
  const defaults: Record<string, string> = { stamp: '冲压', machining: 'CNC', polishing: '打磨', assembly: '装配', outsource: '外发' }
  const code = user.operation_node_codes?.[0]
  const op = code ? operationName(code) : dept === 'qc' ? '线检' : defaults[dept] ?? ''
  const ctx = { user, add, op, dept }
  if (!dept) {
    if (user.role !== 'business') {
      products(ctx)
      planning(ctx)
    }
    orders(ctx)
  } else if (user.role === 'production' && (defaults[dept] || dept === 'warehouse' || dept === 'qc')) {
    if (dept !== 'warehouse') production(ctx)
    if (dept === 'warehouse') warehouse(ctx)
    if (dept === 'qc') quality(ctx)
    receiving(ctx)
  } else return []

  if (dept) add('ledger:reverse', { title: '撤回操作', tab: '操作流水', action: '撤回', record: { 流水号: 'L-001', 操作: dept === 'warehouse' ? '登记入库' : dept === 'qc' ? '派检' : '申请领料', 数量: 50 },
    fields: [input('撤回原因','数量有误')], confirm: '确认撤回', outcome: '已撤回本笔操作，保留原流水与撤回记录。' }, ['ledger:view'])
  for (const [permission, tab, title, field, value, outcome] of [
    ['stock:view',dept ? '库存' : '物料','查询仓库库存','仓位','半成品仓','半成品仓有 50 件主体，已完成打磨。'],
    ['sales:stock','成品库存','查询成品库存','厂编','Z8739','成品仓1 同厂编两个版本共 80 件。'],
    ['sales:view','出库记录','查询出库记录','订单号','SO-001','已发货 50 件。'],
    ['plan:progress','生产计划','查看生产进度','计划号','P-001','任务 100 件，已合格入库 50 件。'],
    ['sales:ledger','操作流水','查询销售流水','订单号','SO-001','已找到销售出库记录 50 件。'],
    ['order:progress','客户订单','查看订单进度','订单号','SO-001','已交货 50 件，剩余 50 件。'],
    ['preparation:progress','备料计划','查看备料进度','计划号','BP-001','主体 100 件，完成 50 件。'],
    ['stock:summary','物料','查询全厂总量','厂编','Z8739','在工序 30 件，在单 20 件，在仓 50 件，共 100 件。'],
    ['material:document','物料','查询在单物料','单号','DEMO-101','单据待接收，50 件已从来源扣减。'],
    ['ledger:view','操作流水','追溯物料流水','单号','DEMO-101','已找到 50 件物料的交接记录。'],
  ] as const) {
    if (dept && /^(sales:|order:|plan:|preparation:|stock:summary)/.test(permission)) continue
    if (dept && dept !== 'warehouse' && permission === 'stock:view') continue
    if (dept === 'qc' && permission === 'material:document') continue
    if (dept === 'warehouse' && permission === 'material:document') continue
    if (user.role === 'business' && !permission.startsWith('sales:')) continue
    add(permission, { title, tab, action: '查询', header: true, fields: [input(field,value)], confirm: '查询',
      record: permission.startsWith('sales') ? { 客户: 'Celine' } : field === '计划号' ? { ...work, 计划号: value } : stock, outcome })
  }
  if (user.role === 'planner') {
    add('sales:records', { title: '查看销售出库', tab: '物料', action: '销售出库', record: { 客户: 'Celine' },
      fields: [input('订单号','SO-001')], confirm: '查询', outcome: '已出库 50 件。' })
  }
  return list.sort((a,b) => a.tab.localeCompare(b.tab, 'zh-CN'))
}

export { default as RequestPractice } from './requisitions/RequestPractice.vue'
