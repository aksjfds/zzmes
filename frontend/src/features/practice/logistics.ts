import { count, input, pick, results, stock, work, type Context, type Paper } from './model'

export function receiving({ add, dept, op }: Context) {
  const receive = (grant: string, title: string, paper: Paper) => {
    const { count: n, repair } = paper
    add(grant, { title, tab: '物料交接', action: '确认接收', incoming: true, paper,
      record: { 单号: 'DEMO-101', 方向: paper.from + ' → ' + paper.to, 物料: '主体', 数量: n, 状态: '待接收' },
      fields: repair ? [input('合格实收', n - repair), input('返修实收', repair)] : [input('实收数量', n)],
      confirm: '确认接收', outcome: repair ? '已分别接收合格件 45 件、返修件 3 件。' : n + ' 件已转入' + paper.to + '，在单数量归零。' })
  }
  if (dept === 'warehouse') {
    receive('handoff:stock-receive', '接收合格入库单', { kind: 'warehouse_in', from: '线检', to: '半成品仓', count: 45 })
    receive('handoff:scrap-receive', '接收报废入库单', { kind: 'scrap_in', from: '线检', to: '报废仓', count: 2 })
  } else if (dept === 'qc') {
    receive('qc:receive', '接收送检单', { kind: 'inspection', from: '打磨', to: op, count: 50 })
  } else {
    receive('handoff:receive', '接收仓库发料单', { kind: 'requisition', from: '半成品仓', to: op, count: 50 })
    receive('handoff:move-receive', '接收移料单', { kind: 'operation_transfer', from: op === '振机' ? '打磨' : op === 'CNC' ? '冲压' : 'CNC', to: op, count: 50 })
    receive('return:receive', '接收回料单', { kind: 'return_transfer', from: '线检', to: op, count: 48, repair: 3 })
  }
  const receiveGrant = dept === 'warehouse' ? 'handoff:stock-receive' : dept === 'qc' ? 'qc:receive' : 'handoff:receive'
  const paper: Paper = dept === 'warehouse' ? { kind: 'warehouse_in', from: '线检', to: '半成品仓', count: 50 }
    : dept === 'qc' ? { kind: 'inspection', from: '打磨', to: op, count: 50 }
      : { kind: 'requisition', from: '半成品仓', to: op, count: 50 }
  add('document:print', { title: '打印交接单据', tab: '物料交接', action: '单据', incoming: true, paper, effect: 'print',
    record: { 单号: 'DEMO-108', 数量: paper.count, 状态: '待接收' }, fields: [], confirm: '打印单据',
    outcome: '已完成打印练习，未发送打印任务。' }, ['handoff:view'])
  const record = { 单号: 'DEMO-102', 方向: paper.from + ' → ' + paper.to, 数量: 50, 状态: '待接收' }
  add(receiveGrant, { title: '少收与遗失登记', tab: '物料交接', action: '确认接收', incoming: true, paper, record,
    fields: [input('实收数量', 48, '单据 50 件，实际点收 48 件。请按实收填写。'), input('接收备注', '清点少2件')],
    confirm: '确认接收', outcome: '已接收 48 件，差额 2 件记为遗失。' })
  add('handoff:cancel-incoming', { title: '取消待接收单据', tab: '物料交接', action: '取消', incoming: true, paper, record, fields: [input('取消原因','数量有误')],
    confirm: '确认取消', outcome: '单据已取消，50 件已退回' + paper.from + '。' })
}

export function quality({ add, op }: Context) {
  const ticket = { 送检单: 'DEMO-201', ...work, 送检数量: 50 }
  add('qc:assign', { title: '质检派工', tab: '派工', action: '派检', record: { ...ticket, 状态: '待派检' },
    fields: [pick('质检员', '陈静', '张芳')], confirm: '确认派检', outcome: '50 件已派给陈静，送检单转为待检验。' })
  add('qc:inspect', { title: '录入质检结果', tab: '派工', action: '录入结果', record: { ...ticket, 状态: '待检验' },
    fields: results, confirm: '确认录入', outcome: '50 件已检验。过程合格和返修件可回料，报废件需报废入库。' })
  add('qc:reinspect', { title: '录入复检结果', tab: '派工', action: '录入结果', record: { ...ticket, 送检数量: 3, 类型: '复检' },
    fields: [input('合格数量', 3)], outcome: '复检 3 件全部合格。' })
  add('return:create', { title: '合格与返修回料', tab: '派工', action: '回料', record: { ...ticket, 合格: 45, 返修: 3, 报废: 2 },
    fields: [], paper: { kind: 'return_transfer', from: op, to: '打磨', count: 48, repair: 3 },
    outcome: '合格 45 件和返修 3 件已分行发出。报废 2 件留在品质部。' })
  add('return:create', { title: '主流程返修回料', tab: '派工', action: '回料', record: { ...ticket, 类型: '主流程', 合格: 47, 返修: 3 },
    fields: [], paper: { kind: 'return_transfer', from: op, to: '打磨', count: 3, repair: 3 },
    outcome: '仅 3 件返修件回料。合格件在物料页办理入库。' })
  for (const scrap of [false, true]) {
    const title = scrap ? '报废入库' : '合格入库'
    const to = scrap ? '报废仓' : '半成品仓'
    const n = scrap ? 2 : 45
    add(scrap ? 'qc:scrap-issue' : 'qc:good-in', { title, tab: '物料', action: title,
      record: { ...stock, 质量: scrap ? '报废' : '合格', 数量: n }, fields: [pick('入库去向', to)],
      paper: { kind: scrap ? 'scrap_in' : 'warehouse_in', from: op, to, count: n }, outcome: n + ' 件已发往' + to + '，待仓库接收。' })
  }
}

export function warehouse({ add }: Context) {
  add('material-request:ticket', { title: '领料申请发料', tab: '领料处理', action: '开单', record: { 申请单号: 'DEMO-001', ...work, 申请数: 50 },
    fields: [], paper: { kind: 'requisition', from: '胚料仓', to: 'CNC', count: 50 }, outcome: '库存减少 50 件，转为在单物料，等待机加部接收。' })
  add('warehouse:manual-stock', { title: '登记入库', tab: '库存', action: '登记入库', header: true, record: { ...stock, 数量: 20 },
    fields: [pick('仓位','半成品仓','胚料仓'), pick('厂编','Z8739-B01'), pick('物料','主体','过桥'), pick('已加工工序','打磨','CNC'), count()],
    confirm: '确认入库', outcome: '半成品仓新增 50 件，已加工工艺留空，不计计划进度。' })
  const purchase = [pick('工序任务','P-001 · 外购件'), pick('仓位','外购件仓')]
  add('warehouse:purchase-receive', { title: '外购入库', tab: '库存', action: '外购入库', header: true,
    record: { 计划号: 'P-001', 物料: '外购件', 任务数: 100 }, fields: [...purchase, input('采购数量', 100), input('接收数量', 60),
      input('实收数量', 55), input('退货数量', 5), input('备注', '表面划伤')], confirm: '确认入库',
    outcome: '已入库 55 件，退货 5 件。本次合格实收计入外购进度。' })
  add('warehouse:purchase-receive', { title: '外购分批收货', tab: '库存', action: '外购入库', header: true,
    record: { 采购记录: 'CG-001', 采购数量: 100, 已收: 60 }, fields: [...purchase, pick('采购记录','CG-001 · 待收 40 件','新增采购'),
      input('接收数量', 40), input('实收数量', 40), input('退货数量', 0)], confirm: '确认入库', outcome: '本批入库 40 件，同一采购记录已收齐 100 件。' })
  add('warehouse:sales-confirm', { title: '确认销售出库', tab: '物料交接', action: '确认出库', record: { 出库单号: 'XS-001', 客户: 'Celine', 订单行: 1, 客编: 'CL-01', 厂编: 'Z8739-B01', 仓位: '成品仓1', 应出库: 50, 状态: '待出库' },
    incoming: true, fields: [], effect: 'ship', confirm: '确认出库',
    outcome: '确认出库即发货。库存扣减 50 件，订单已发货数量增加 50 件。' }, ['sales:records'])
}
