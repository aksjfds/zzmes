import { body, due, order, pin, plan, product, table, time, type Cell } from './sample'

const identity = '计划类型|计划号|客户单号|厂编|物料编码|物料名称|'
const quality = '合格数|返修数|报废数|遗失数'
const inspector = '质检类型|检验车间|质检工人编号|姓名|'
const results = [180, 12, 6, 2]
const worker = ['过程质检', 'IPQC', 'QC-01', '林静']

function report(title: string, columns: string, values: (item: number) => Cell[]) {
  return table(title, identity + columns, ['主体', '插销'].map((name, i) =>
    ['生产', plan, order, 'Z8739-B01', 'Z8739-0' + (i + 1), name, ...values(i + 1)]))
}

const progressColumns = '计划号|客户 / 客户单号|厂编|物料|'
const production: Cell[] = [[plan, '生产'], ['Celine', order], product]
const stocking: Cell[] = [['B-TEST-001', '备料'], '—', product]
const metrics = '派工|返修派工|加工提交|送检|质检实收|结果登记|复检|累计合格|累计返修|累计报废|遗失'

export const reports = [
  table('生产进度总表', progressColumns + '订单交期|订单数|已入库 / 计划数', [
    [...production, ['手袋扣', 'Z8739'], due, 1500, '150 / 600'],
    [...stocking, pin, '—', '—', '0 / 400'],
  ]),
  table('部门生产进度', progressColumns + '工序|订单交期|交料日期|完成数 / 计划数', [
    [...production, body, 'CNC', due, '2026-12-18', '180 / 600'],
    [...stocking, pin, 'NC', '—', '2026-12-20', '80 / 400'],
  ], [
    table('工序明细', metrics, [[200, 0, 200, 200, 200, 200, 0, ...results]]),
    table('工序明细', metrics, [[100, 0, 80, 0, 0, 80, 0, 80, 0, 0, 0]]),
  ]),
  report('出料明细', '业务单号|行号|来源物料编码|单据类型|发出部门|接收部门|发出件数|实收件数|接收遗失|接收时间',
    i => ['MOVE-TEST-00' + i, 1, 'Z8739-0' + i, '工序移料', '机加部', '机加部', 200, 198, 2, time]),
  report('派工明细报表', '执行单类型|执行单号|工艺车间|工艺编号|工艺名称|工人编号|工人姓名|派工数量|加工记录|结果单|实际工时|' + quality + '|开单时间',
    i => ['派工', 'A-TEST-00' + i, 'CNC', 'CNC-01', '粗加工', 'W-001', '王明', 200, 'P-TEST-01' + i, 'Z-TEST-00' + i, 3.5, ...results, time]),
  report('质检明细', '原执行类别|原执行单|送检单|派检单|' + inspector + '送检目标数|送检实收|接收遗失|派检数|实检数|' + quality + '|原实际加工工时|结果时间',
    i => ['派工', 'A-TEST-00' + i, 'I-TEST-00' + i, 'Q-TEST-00' + i, ...worker, 200, 200, 0, 200, 200, ...results, 3.5, time]),
  report('表面处理工人统计', '执行类别|工艺车间|工人编号|工人姓名|工艺编号|工艺名称|执行次数|派工数量|实际工时|' + quality,
    () => ['派工', '打磨车间', 'W-003', '张强', 'POL-01', '粗光', 2, 200, 4, ...results]),
  report('质检工人统计', '原执行类别|' + inspector + '派检次数|派检数|实检数|' + quality,
    () => ['派工', ...worker, 1, 200, 200, ...results]),
]
