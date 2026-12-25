import { body, date, dialog, due, identity, order, orderColumns, pin, plan, product, table, time, type Cell } from './sample'

const task = '计划号|' + identity + '|工序|上游 / 下游|'
const taskEnd = '完成数 / 计划数|交料日期|状态|操作'
const route: Cell = ['V1', '粗加工 → 精加工']
const neighbors: Cell = ['冲压', 'NC']
const planColumns = '厂编|品名|已入库 / 计划数|排产日期'
const stockColumns = '厂编|品名|物料|已入库 / 计划数|排产日期'
const lineColumns = '订单行|客编|生产计划|已发货 / 订单数'
export const planning = [
  table('客户订单', orderColumns, [
    [order, 'Celine', date, due, '已发布'],
    ['SO-TEST-003', 'Celine', date, due, '已完成'],
  ], [
    table('订单行进度', lineColumns, [
      [1, 'CL-8739-GD', [plan + ' · 600', 'P-TEST-004 · 400'], '150 / 1500'],
      [2, 'CL-8739-SV', '—', '30 / 500'],
    ]),
    table('订单行进度', lineColumns, [[1, 'CL-8739-GD', 'P-TEST-005 · 120', '120 / 120']]),
  ], 'planning.orders'),
  table('生产计划', '计划号|来源计划|客户单号|创建日期|交货日期|状态|操作', [
    [plan, '—', order, '2026-12-15', due, '已发布', '补料 撤回发布 完成'],
    ['P-TEST-002', '—', order, '2026-12-15', due, '草稿', '编辑 发布 取消计划'],
    ['P-TEST-003', '—', order, '2026-12-16', due, '已取消', ''],
    ['P-TEST-004', '—', order, '2026-12-17', due, '已发布', '撤回发布 完成'],
    ['P-TEST-005', '—', 'SO-TEST-003', '2026-12-18', due, '已完成', ''],
    ['P-TEST-006', plan, order, '2026-12-19', due, '已发布', '撤回发布 完成'],
  ], [
    table('生产计划明细', planColumns + '|操作', [
      ['Z8739-B01', '手袋扣', '150 / 600', '2026-12-16 至 2026-12-22', '排产 冻结'],
      [['Z8802-A02', '已冻结'], '双针日字扣', '30 / 200', '2026-12-18', '解冻'],
    ]),
    table('生产计划明细', planColumns, [['Z8739-B01', '手袋扣', '0 / 400', '未排产']]),
    table('生产计划明细', planColumns, [['Z8739-B01', '手袋扣', '0 / 200', '未排产']]),
    table('生产计划明细', planColumns + '|操作', [['Z8739-B01', '手袋扣', '0 / 400', '未排产', '排产 冻结']]),
    table('生产计划明细', planColumns, [['Z8739-B01', '手袋扣', '120 / 120', '2026-12-20']]),
    table('补料计划明细', planColumns + '|操作', [['Z8739-B01', '手袋扣', '0 / 40', '未排产', '排产 冻结']]),
  ]),
  table('备料计划', '计划号|创建日期|状态|备注|操作', [
    ['B-TEST-001', date, '已发布', '常用配件及成品备货', '排产 撤回发布 完成'],
    ['B-TEST-002', '2026-12-13', '草稿', '补充插销', '编辑 发布 取消计划'],
    ['B-TEST-003', '2026-12-10', '已完成', '成品备货', ''],
    ['B-TEST-004', '2026-12-09', '已取消', '需求变更', ''],
  ], [
    table('备料计划明细', stockColumns, [
      ['Z8739-B01', '手袋扣', 'Z8739-01 · 主体', '100 / 300', '2026-12-15 至 2026-12-18'],
      ['Z8739-B01', '手袋扣', 'Z8739 · 成品', '0 / 100', '未排产'],
    ]),
    table('备料计划明细', stockColumns, [['Z8739-B01', '手袋扣', 'Z8739-02 · 插销', '0 / 200', '未排产']]),
    table('备料计划明细', stockColumns, [['Z8802-A01', '双针日字扣', 'Z8802 · 成品', '120 / 120', '2026-12-12']]),
    table('备料计划明细', stockColumns, [['Z8739-B01', '手袋扣', 'Z8739 · 成品', '0 / 50', '未排产']]),
  ]),
  table('排产', task + '工艺路线|负责部门|' + taskEnd, [
    [[plan, '生产'], product, body, 'CNC', neighbors, route, '机加部', '200 / 800', due, '已发布', '排产'],
    [['B-TEST-001', '备料'], product, body, '打磨', ['NC', '振机'], '未配置', '表面处理部', '100 / 300', due, '已冻结', ''],
  ]),
  dialog('后续任务', '工序|物料|当前交料日期', [['NC', body, '2026-12-18'], ['打磨', body, '2026-12-20']]),
  table('工序进度', '部门|物料|工序|完成数 / 任务量|交料日期', [
    ['机加部', body, 'CNC', '200 / 800', due], ['机加部', body, 'NC', '180 / 800', due],
  ]),
  table('入库进度', '仓位|发出物料|实收物料|实收量', [['胚仓', body, body, 500], ['成品仓', '手袋扣装配体', '手袋扣', 180]]),
]

function execution(outsource: boolean) {
  const worker = outsource ? '东兴电镀厂' : '王明'
  const process = outsource ? '外发电镀' : '精加工'
  return table(outsource ? '委外派工明细' : '派工明细', '单据|' + (outsource ? '加工商' : '工人') + '|工艺|数量|状态|操作', [
    [['派工 · A-TEST-011', time], worker, process, 100, '加工中', '自检录入'],
    [['派工 · A-TEST-012', time], worker, process, 50, '已送检', '查看送检单'],
  ])
}

const dispatch = '计划号|' + identity + '|数量|可派工|已加工|操作'
export const workshop = [
  table('工序任务', task + '工艺路线|' + taskEnd, [
    [[plan, '生产'], product, body, '打磨', ['NC', '振机'], ['V2', '粗光 → 清光'], '150 / 800', due, '已发布', '配置工艺'],
    [[plan, '生产'], product, body, '振机', ['打磨', '装配'], '—', '120 / 800', due, '已发布', ''],
  ]),
  table('冲压任务', task + '工艺路线|' + taskEnd, [
    [[plan, '生产'], product, body, '冲压', ['—', 'CNC'], '未配置', '500 / 800', due, '已发布', '投料 出料 配置工艺'],
  ]),
  table('直接派工任务', task + '完成数 / 计划数|交料日期|状态', [
    [[plan, '生产'], product, pin, '钻床', ['CNC', '装配'], '200 / 1600', due, '已发布'],
  ]),
  table('派工', dispatch, [
    [plan, product, body, 350, 200, ['粗加工'], '派工'], [plan, product, pin, 100, 0, ['粗加工', '精加工'], '送检'],
    [plan, product, body, 12, 0, ['粗加工', '精加工'], '返修 查看结果'],
  ], [execution(false)]),
  table('装配派工', dispatch.replace('物料', '装配体'), [
    [plan, product, ['Z8739', '手袋扣'], 240, 240, '—', '派工'],
  ], [table('配件明细', '配件|单套用量|数量|可用', [[body, 1, 350, 350], [pin, 2, 480, 480]])]),
  table('委外派工', dispatch, [[plan, product, body, 200, 50, '—', '派工']], [execution(true)]),
  dialog('派工投料', '物料|数量|投入数量', [[body, 350, 100], [pin, 480, 200]]),
]

export const quality = [
  table('送检单', '送检单|' + identity + '|检验类型|实收 / 送检|检验人 / 派检单|质检结果|状态|操作', [
    [['I-TEST-004', '派工 A-TEST-004'], product, pin, ['IPQC', '过程'], '— / 120', '—', '—', '待接收', '物料交接'],
    [['I-TEST-003', '返修 F-TEST-001'], product, body, ['IPQC', '过程 · 复检'], '12 / 12', '—', '—', '待派检', '派检'],
    ['I-TEST-002', product, body, ['IQC', '主流程'], '500 / 500', ['刘静', 'Q-TEST-002'], '—', '待检验', '录入结果'],
    [['I-TEST-001', '派工 A-TEST-001'], product, body, ['IPQC', '过程'], '200 / 200', ['林静', 'Q-TEST-001'], ['合格 180 · 返修 12', '报废 6 · 遗失 2'], '已检验', '回料'],
  ]),
  table('品质部物料', '计划号|' + identity + '|质量|数量（件）|操作', [
    [plan, product, body, '合格', 180, '合格入库'], [plan, product, body, '报废', 6, '报废入库'],
  ]),
]
