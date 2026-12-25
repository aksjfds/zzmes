import { body, dialog, identity, pin, plan, product, table, time, type Cell } from './sample'

function requests(processing: boolean) {
  const columns = '申请单号|计划号|' + (processing ? '申请部门|' : '') + '工序|' + identity + '|申请数|发料数|仓位|申请时间|状态'
  const states = [processing ? '待开单' : '待处理', '待接收', '已接收', '已取消']
  return table(processing ? '领料处理' : '领料申请', columns + '|操作', states.map((state, i) => [
    'R-TEST-00' + (5 - i), plan, ...(processing ? ['机加部'] : []), 'CNC', product, i % 2 ? pin : body,
    100 + i * 20, i === 1 ? 80 : i === 2 ? 140 : '—', '胚仓', time, state, i ? '' : processing ? '开单' : '取消',
  ]))
}

export const picking = [
  requests(false), requests(true),
  dialog('申请明细', identity + '|申请数量（件）', [[product, body, 200], [product, pin, 400]]),
  dialog('申请领料 · 选料', '选择|物料|库存|申请数', [['是', body, 350, 200], ['否', pin, 480, 0]]),
  dialog('开单 · 领料明细', identity + '|数量', [[product, body, 200], [product, pin, 400]]),
]

const operation = '计划号|' + identity + '|'
const progress = '工序|上游 / 下游|数量|已加工|状态'
const cnc: Cell[] = ['CNC', '冲压 / NC', 180, ['粗加工', '精加工'], '待交接']
const nc: Cell[] = ['NC', 'CNC / 打磨', 50, '—', '加工中']
export const stocks = [
  table('库存', '仓位|' + identity + '|数量|已加工工序|已加工工艺|操作', [
    [['胚仓', 'WH-01'], product, body, 350, ['冲压'], ['冲切'], '转仓'],
    [['外购件仓', 'WH-09'], product, pin, 480, ['外购入库'], '—', '转仓'],
    ['半成品仓', product, body, 80, ['冲压', 'CNC'], ['粗加工', '精加工'], ''],
    ['成品仓', product, ['Z8739', '手袋扣'], 180, ['装配'], ['组装'], ''],
  ]),
  table('工序内物料', operation + progress + '|操作', [[plan, product, body, ...cnc, '移料'], [plan, product, pin, ...nc, ''],
    [plan, product, body, '打磨', '入库 / 振机', 80, ['粗光'], '已冻结', '转仓'],
    [plan, product, body, 'CNC', '冲压 / NC', 6, ['粗加工'], '报废', '报废入库']]),
  table('PMC · 工序内', operation + '部门|' + progress, [[plan, product, body, '机加部', ...cnc], [plan, product, pin, '机加部', ...nc]]),
  table('在单物料', '单据|' + identity + '|流向|数量|状态', [
    [['送检单', 'I-TEST-004'], product, pin, '机加部 → 品质部', 120, '待接收'],
    [['仓库发料单', 'PICK-TEST-001'], product, body, '胚仓 → 机加部', 200, '待接收'],
  ]),
]

export const ledger = [
  table('操作流水', '操作内容|去向|计划号|厂编|物料|数量|操作人|操作时间|操作', [
    [['送检开单', 'I-TEST-005'], 'CNC → IPQC', plan, product, body, 200, '陈琳', time, '详情 撤回'],
    [['派工', 'A-TEST-005'], 'CNC → 王明 · 粗加工', plan, product, body, 200, '李文', '2026-12-14 09:20', '详情'],
    ['外购入库', '外购 → 外购件仓', plan, product, pin, 480, '王莉', '2026-12-14 09:00', '详情'],
  ]),
  dialog('流水物料', '计划号|厂编|物料编码|物料名称|单据数量', [[plan, product, 'Z8739-01', '主体', 200]]),
  dialog('物料流向', '物料|发出|接收|数量', [[body, '机加部 · CNC', '品质部 · IPQC', 200]]),
  dialog('记账明细', '位置|实物变化|接收遗失|已交货变化|追溯', [
    ['在单', -200, 2, 0, '来源 去向'], ['工序内', 198, 0, 0, '来源 去向'],
  ]),
  dialog('物料来源与去向', '来源行|产出行|数量', [['查看来源', '查看去向', 150], ['查看来源', '查看去向', 50]]),
  dialog('关联流水', '流水号|操作内容|操作人|时间', [['L-TEST-002', '送检开单', '陈琳', time], ['L-TEST-001', '派工', '李文', '2026-12-14 09:20']]),
]
