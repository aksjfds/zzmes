import { documentScanText } from '@/shared/printing/documentScanText'
import { documentKinds, type DocumentKind } from '@/features/inventory/operations'
import { businessSheet } from '@/features/documents/businessSheet'
import { deliverySheet } from '@/features/documents/deliverySheet'
import { deliveryNote } from '@/features/inventory/salesDispatch'
import { kindLabels } from '@/features/inventory/materialStatus'
import type { Field, PrintSheet as PrintSample } from '@/shared/printing/sheet'

const product = 'Z8739-B01'
const part = ['Z8739-01', '主体']
const material = [product, ...part]
const columns = ['厂编', '物料编码', '名称']
const created = '2026-12-14T09:00:00+08:00'
const plan = 'P-TEST-001'
const assignment = 'A-TEST-001'
const inspection = 'I-TEST-001'
const request = 'R-TEST-001'
const result = 'Z-TEST-001'
const order = 'SO-TEST-001'


function business(kind: Exclude<DocumentKind, 'inspection' | 'material_move' | 'sales_shipment'>,
  no: string, fields: Field[], columns: string[], rows: PrintSample['rows'], signatures: string[], note?: string): PrintSample {
  return { createdAt: created, title: documentKinds[kind], no, qr: kind + ':' + no, fields, columns, rows, signatures, note }
}

function movement(kind: keyof typeof kindLabels, no: string, from: string, to: string,
  quantity: number, fields: Field[], received?: number): PrintSample {
  const lost = received == null ? null : quantity - received
  return {
    createdAt: created, title: kindLabels[kind] + '单', no, qr: documentScanText(no),
    fields: [['发出', from], ['接收', to], ['计划号', plan], ...fields],
    columns: [...columns, '发出数量', '实收数量', '遗失数量'],
    rows: [[...material, quantity, received ?? '', lost ?? '']],
    signatures: ['开单人', '发出人', '接收人'],
    note: lost ? '清点少收 ' + lost + ' 件' : '',
  }
}

const shipment = deliveryNote({
  kind: 'sales_shipment', no: 'S-TEST-001', header: { customer_name: 'Celine', order_no: order, created_at: created },
  sections: { lines: [
    { order_line_no: 1, customer_product_code: 'CL-8739-GD', quantity: 100 },
    { order_line_no: 1, customer_product_code: 'CL-8739-GD', quantity: 50 },
    { order_line_no: 2, customer_product_code: 'CL-8739-SV', quantity: 30 },
  ] },
  context: {}, events: [],
})

const variants: Record<string, string> = {
  'I-TEST-001': '过程', 'I-TEST-002': '主流程', 'I-TEST-003': '复检', 'I-TEST-005': '冻结转仓',
  'Z-TEST-001': '质检', 'Z-TEST-002': '自检', 'IN-TEST-001': '常规', 'IN-TEST-005': '冻结转仓',
}
export function sampleLabel(sample: PrintSample) {
  const variant = variants[sample.no]
  return variant ? sample.title + ' · ' + variant : sample.title
}

const machining = '机加部 · CNC'
const qc = '品质部 · IPQC'
const workers = ['派工人', '加工人', '复核人']
const approvals = ['制单人', '审核人']
const resultField: Field = ['检验结果单', result]

export const sampleGroups: { name: string; samples: PrintSample[] }[] = [
  { name: '计划与领料', samples: [
    business('production_plan', plan, [['客户单号', order], ['状态', '已发布']],
      ['厂编', '品名', '计划数量'], [[product, '手袋扣', 800]], approvals, '分批交货'),
    businessSheet({
      kind: 'production_plan', no: 'P-TEST-006', header: { created_at: created, order_no: order, source_plan_no: plan, status: 'published' },
      sections: { items: [{ product_code: 'Z8739', finishing_code: 'B', version: '01', product_name: '手袋扣', quantity: 40 }] },
      context: {}, events: [],
    }),
    business('stocking_plan', 'B-TEST-001', [['状态', '已发布'], ['制单人', '陈琳']],
      [...columns, '类型', '备料数量'], [[...material, '配件', 300], [product, 'Z8739', '手袋扣', '成品', 100]], approvals),
    business('material_request', request, [['申请工序', machining], ['仓位', '胚仓'], ['计划号', plan]],
      [...columns, '申请数量'], [[...material, 200]], ['申请人', '审核人']),
    movement('requisition', 'PICK-TEST-001', '仓库部 · 胚仓', machining, 200, [['领料申请单', request]]),
  ] },
  { name: '生产与加工', samples: [
    business('assignment', assignment, [['计划号', plan], ['工序', machining]],
      [...columns, '工艺', '工人', '派工数量'], [[...material, '粗加工', '王明', 200]], workers),
    businessSheet({
      kind: 'assignment', no: 'A-TEST-003',
      header: { created_at: created, task_id: 1, process_code: 'OS-03', worker_code: 'OS-01', quantity: 150 },
      context: {
        tasks: [{ id: 1, department_code: 'outsource', operation_node_code: 'OP-OUTSOURCE', plan_no: plan,
          product_code: 'Z8739', finishing_code: 'B', version: '01', item_code: part[0], item_name: part[1] }],
        processes: [{ code: 'OS-03', name: '外发电镀' }], workers: [{ code: 'OS-01', name: '东兴电镀厂' }],
      }, sections: {}, events: [],
    }),
    business('processing_record', 'P-TEST-002', [['计划号', plan], ['派工单', assignment], ['工序', machining]],
      [...columns, '工艺', '工人', '加工数量', '工时（小时）'], [[...material, '粗加工', '王明', 200, 3.5]], ['加工人', '记录人']),
    movement('operation_transfer', 'MOVE-TEST-001', machining, '机加部 · NC', 200, [['接收人', '李文']], 198),
    business('repair', 'F-TEST-001', [['计划号', plan], ['原派工单', assignment], resultField],
      [...columns, '工艺', '工人', '返修数量'], [[...material, '粗加工', '王明', 12]], workers),
  ] },
  { name: '送检与回料', samples: [
    movement('inspection', inspection, machining, qc, 200,
      [['派工单', assignment], ['工艺', '粗加工'], ['工人', '王明']]),
    movement('inspection', 'I-TEST-002', '冲压部 · 冲压', '品质部 · IQC', 500, []),
    movement('inspection', 'I-TEST-003', machining, qc, 12, [['工艺', '粗加工'], ['工人', '王明']]),
    movement('inspection', 'I-TEST-005', '表面处理部 · 打磨', '品质部 · 线检', 80, [['用途', '冻结转仓']]),
    business('quality_assignment', 'Q-TEST-001', [['送检单', inspection], ['检验工序', qc]],
      [...columns, '检验员', '派检数量'], [[...material, '林静', 200]], ['派检人', '检验员']),
    business('inspection_result', result, [['送检单', inspection], ['派检单', 'Q-TEST-001'], ['检验员', '林静']],
      [...columns, '检验数量', '合格', '返修', '报废', '遗失'], [[...material, 200, 180, 12, 6, 2]], ['检验员', '复核人']),
    business('inspection_result', 'Z-TEST-002', [['计划号', plan], ['加工记录', 'P-TEST-002']],
      [...columns, '检验数量', '合格', '返修', '报废', '遗失'], [[...material, 200, 196, 4, 0, 0]], ['检验员', '复核人']),
    {
      ...movement('return_transfer', 'RETURN-TEST-001', qc, machining, 192, [resultField]),
      columns: ['下一步', '质检结果', ...columns, '发出数量', '实收数量', '遗失数量'],
      rows: [['精加工', '合格', ...material, 180, 180, 0], ['粗加工', '返修', ...material, 12, 12, 0]],
    },
  ] },
  { name: '仓库与销售', samples: [
    movement('warehouse_in', 'IN-TEST-001', '品质部 · IQC', '仓库部 · 胚仓', 500, [['送检单', 'I-TEST-002']]),
    movement('scrap_in', 'SCRAP-TEST-001', qc, '仓库部 · 报废仓', 6, [resultField]),
    movement('warehouse_in', 'IN-TEST-005', '品质部 · 线检', '仓库部 · 半成品仓', 80, [['送检单', 'I-TEST-005']]),
    deliverySheet(shipment),
  ] },
]
