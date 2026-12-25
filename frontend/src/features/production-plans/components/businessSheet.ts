import { operationName } from '@/features/process-designer'
import { departmentNames } from '@/features/production-departments'
import { formatFactoryCode, hasProductEdition } from '@/shared/format/factoryCode'
import { maxQrTextBytes } from '@/shared/printing/qrCode'
import type { Field, PrintSheet } from '@/shared/printing/sheet'
import { assignmentLabel, documentKinds, type DocumentData } from '../api/operations'

type Row = Record<string, unknown>
type Body = Pick<PrintSheet, 'fields' | 'columns' | 'rows' | 'signatures'>
const material = ['厂编', '物料编码', '名称']
const statuses: Record<string, string> = { draft: '草稿', published: '已发布', completed: '已完成', cancelled: '已取消' }
const text = (value: unknown) => value == null ? '' : String(value)

function factory(row: Row) {
  return hasProductEdition(row) ? formatFactoryCode(row) : text(row.product_code)
}

function materialCells(row: Row) {
  return [factory(row), text(row.item_code), text(row.item_name)]
}

function planSheet({ header, sections, kind }: DocumentData): Body {
  const production = kind === 'production_plan'
  const status: Field = ['状态', statuses[text(header.status)] || text(header.status)]
  return {
    fields: production
      ? header.source_plan_no ? [['客户单号', text(header.order_no)], ['来源计划', text(header.source_plan_no)], status]
        : [['客户单号', text(header.order_no)], status]
      : [status, ['制单人', text(header.creator_name)]],
    columns: production ? ['厂编', '品名', '计划数量'] : [...material, '类型', '备料数量'],
    rows: (sections.items ?? []).map(item => production
      ? [factory(item), text(item.product_name), text(item.quantity)]
      : [...materialCells(item), item.item_kind === 'part' ? '配件' : '成品', text(item.quantity)]),
    signatures: ['制单人', '审核人'],
  }
}

export function assignmentTitle({ header, context }: DocumentData) {
  const tasks = context.tasks as Row[] | undefined
  return assignmentLabel(tasks?.find(task => task.id === header.task_id)?.department_code)
}

function executionSheet({ kind, header, context, sections }: DocumentData): Body {
  const execution = (context.execution ?? {}) as Row
  const find = (key: string, id: unknown, field = 'id') =>
    (context[key] as Row[] | undefined)?.find(row => row[field] === id)
  const name = (key: string, code: unknown) => text(find(key, code, 'code')?.name ?? code)
  const task = find('tasks', header.target_task_id ?? header.task_id ?? execution.task_id)
  const plan: Field = ['计划号', text(task?.plan_no)]
  const operation = (department: unknown, code: unknown) =>
    [departmentNames[text(department)], code && operationName(text(code))].filter(Boolean).join(' · ')
  const step = operation(task?.department_code, task?.operation_node_code)
  if (kind === 'material_request') {
    return {
      fields: [['申请工序', step], ['仓位', name('warehouses', header.warehouse_code)], plan],
      columns: [...material, '申请数量'],
      rows: (sections.items ?? []).map(item => [...materialCells(item), text(item.quantity)]),
      signatures: ['申请人', '审核人'],
    }
  }
  const stock = find('stocks', header.stock_id ?? header.output_stock_id ?? execution.output_stock_id)
  const cells = materialCells(stock ?? task ?? {})
  const inspector = name('workers', header.inspector_worker_code ?? execution.inspector_worker_code)
  const inspection: Field = ['送检单', text(header.inspection_no ?? execution.inspection_no)]
  if (kind === 'quality_assignment') {
    return {
      fields: [inspection, ['检验工序', operation('qc', execution.qc_node_code)]],
      columns: [...material, '检验员', '派检数量'],
      rows: [[...cells, inspector, text(execution.inspection_received_quantity)]],
      signatures: ['派检人', '检验员'],
    }
  }
  if (kind === 'inspection_result') {
    const counts = ['passed', 'repair', 'scrap', 'lost'].map(key => Number(header[key + '_quantity']))
    const fields: Field[] = header.inspection_no
      ? [inspection, ['派检单', text(header.quality_assignment_no)], ['检验员', inspector]]
      : [plan, ['加工记录', text(header.processing_record_no)]]
    return {
      fields, columns: [...material, '检验数量', '合格', '返修', '报废', '遗失'],
      rows: [[...cells, counts.reduce((sum, value) => sum + value, 0), ...counts]],
      signatures: ['检验员', '复核人'],
    }
  }
  const process = name('processes', header.process_code ?? execution.process_code)
  const worker = name('workers', header.worker_code ?? execution.worker_code)
  const columns = [...material, '工艺', task?.department_code === 'outsource' ? '加工商' : '工人']
  const row = [...cells, process, worker, text(header.quantity ?? execution.quantity)]
  const fields: Field[] = [plan]
  if (kind === 'processing_record') {
    fields.push(header.repair_no ? ['返修单', text(header.repair_no)] : [assignmentLabel(task?.department_code), text(header.assignment_no)], ['工序', step])
    return {
      fields, columns: [...columns, '加工数量', '工时（小时）'],
      rows: [[...row, text(header.actual_work_hours)]], signatures: ['加工人', '记录人'],
    }
  }
  if (kind === 'repair') {
    if (header.assignment_no) fields.push(['原' + assignmentLabel(task?.department_code), text(header.assignment_no)])
    fields.push(['检验结果单', text(header.source_inspection_result_no)])
  } else fields.push(['工序', step])
  return {
    fields, columns: [...columns, kind === 'repair' ? '返修数量' : '派工数量'],
    rows: [row], signatures: ['派工人', '加工人', '复核人'],
  }
}

export function businessSheet(record: DocumentData): PrintSheet {
  const { kind, no, header } = record
  const code = kind + ':' + no
  const body = kind === 'production_plan' || kind === 'stocking_plan' ? planSheet(record) : executionSheet(record)
  return {
    ...body, title: kind === 'assignment' ? assignmentTitle(record)
      : kind === 'production_plan' && header.source_plan_no ? '补料计划' : documentKinds[kind],
    no, createdAt: text(header.created_at), note: text(header.note),
    qr: new TextEncoder().encode(code).length <= maxQrTextBytes ? code : undefined,
  }
}
