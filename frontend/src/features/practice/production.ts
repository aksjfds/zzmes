import { input, pick, qc, results, stock, task, work, type Context, type Paper } from './model'

export function production({ add, dept, op }: Context) {
  const stamp = dept === 'stamp'
  const vendor = dept === 'outsource'
  const assembly = op === '装配'
  const worker = vendor ? '加工商' : '工人'
  const person = vendor ? '宏达加工厂' : '李明'
  const choose = pick(vendor ? worker : '加工工人', person, vendor ? '星辉加工厂' : '周平')
  const craft = dept === 'qc' ? '外观检验' : ({ 打磨: '表面清光', 振机: '振光', CNC: '粗加工', 装配: '组装', 外发: '外发电镀' } as Record<string,string>)[op] ?? op
  const station = dept === 'qc' ? op : ({ 打磨: '清光车间', 装配: '组装1车间' } as Record<string,string>)[op] ?? op + '车间'
  const route = [craft, op === '打磨' ? '粗光' : '精加工']
  const lot = { ...work, 工序: op, 数量: 50 }
  const inspection: Paper = { kind: 'inspection', from: op, to: '线检', count: 50 }
  const catalog = vendor ? [] : [pick('车间', station)]
  add('grinding:workers:add', { title: '新增' + worker, tab: vendor ? '加工商' : '工人', action: '新增' + worker, header: true,
    fields: [input('编号','W-01'), pick(vendor ? '计价方式' : '工种','计件', ...dept === 'qc' ? [] : ['计时']), ...catalog, input('名称', person)], record: { 归属: vendor ? '委外部' : station }, outcome: person + '已加入档案，可用于派工。' })
  if (!assembly) add('grinding:processes:add', { title: '新增工艺', tab: '工艺', action: '新增工艺', header: true,
    fields: [input('编号','G-01'), ...catalog, input('名称', craft)], record: { 归属: vendor ? '委外部' : station }, outcome: craft + '已添加。' })
  add('grinding:workers:manage', { title: '编辑' + worker, tab: vendor ? '加工商' : '工人', action: '编辑',
    fields: [input('名称', vendor ? '宏达电镀厂' : '李明华')], record: { 编号: 'W-01', 名称: person }, outcome: '档案已更新，编号和归属保持不变。' }, ['grinding:workers:view'])
  if (!assembly) add('grinding:processes:manage', { title: '编辑工艺', tab: '工艺', action: '编辑', fields: [input('名称',craft + '二次处理')],
    record: { 编号: 'G-01', 名称: craft }, outcome: '已保存新的工艺名称。' }, ['grinding:processes:view'])
  if (dept === 'qc') return
  add('material-request:create', { title: '申请领料', tab: '领料申请', action: '申请领料', fields: [], record: {}, outcome: '' })
  add('ledger:reverse', { title: '取消领料申请', tab: '领料申请', action: '取消', fields: [], record: { 申请单号: 'DEMO-001', ...lot, 状态: '待处理' },
    confirm: '确认取消', outcome: '申请已取消，可申请数量恢复 50 件。' }, ['material-request:create', 'material-request:view','ledger:view'])
  if (stamp) {
    add('stamp:reinspect', { title: '出料返修复检', tab: '派工', action: '复检', record: { ...lot, 来源: '冲压出料', 状态: '待返修' },
      fields: [], paper: inspection, outcome: '已按原质检工序送回复检。' })
    add('stamp:output', { title: '冲压出料', tab: '工序任务', action: '出料', record: { ...task, 已投料: 50 },
      fields: [pick('送检工序','线检'), input('本次出料', 50, '投料和出料共用任务上限。已投料 50 件，剩余 50 件全部出料。')],
      paper: inspection, outcome: '已出料 50 件，任务剩余可出料 0 件。' })
  } else {
    if (['CNC', '打磨', '装配'].includes(op)) {
      const name = assembly ? '组装 → 主流程质检' : craft + ' → 自检 → ' + route[1] + ' → 线检'
      add('process-route:create', { title: '创建工艺路线', tab: '工艺路线', action: '新建路线', confirm: '确认创建', header: true, record: stock,
        fields: [input('产品厂编', 'Z8739'), pick('适用范围', op), input('路线版本','01'), pick('工艺', craft), input('加工单价', 0.5),
          ...assembly ? [pick('工艺后检验', '主流程质检', '自检')] : [
            pick('工艺后检验', '自检', '线检'), pick('第二道工艺', route[1]!), input('第二道单价', 0.8),
            pick('第二道检验', '线检', '自检'), { label: '排列工艺', value: route.join(' → '), widget: 'route' as const },
          ]], outcome: '已保存' + name + '，可在工序任务中配置。' })
      add('process-route:configure', { title: '配置工艺', tab: '工序任务', action: '配置工艺', record: { ...task, 工序: op },
        fields: [pick('工艺路线', name, '试制路线')], outcome: '已配置' + name + '，首次派工后锁定。' }, ['department:work-order:view'])
    }
    add('grinding:assign', { title: vendor ? '委外派工' : assembly ? '装配派工' : '生产派工', tab: '派工', action: '派工',
      record: assembly ? { 计划号: 'P-001', 装配体: '金属扣', 可派工: 80 } : { ...lot, 可派工: 50 },
      fields: [...['钻床','振机','NC','焊接'].includes(op) ? [pick('加工工艺',craft)] : [], choose, input(assembly ? '装配体数量' : '派工数量', 30)],
      effect: assembly ? 'bom' : 'assign', confirm: '确认派工',
      outcome: assembly ? '已派工 30 件，投入主体 30 件、过桥 60 件。' : person + '已领料 30 件，剩余可派工 20 件。' })
    const job = { ...lot, [worker]: person, 工艺: craft }
    add('grinding:result', { title: '录入加工结果', tab: '派工', action: '自检录入', expanded: true, record: job, fields: results,
      confirm: '确认录入', outcome: '已录入 45 件合格、3 件返修、2 件报废。主流程质检仍需办理。' })
    add('grinding:assignment-issue', { title: '过程送检', tab: '派工', action: '送检', expanded: true, record: job,
      fields: [qc()], paper: inspection, outcome: '已按派工单送检 50 件，等待品质部接收。' })
    add('grinding:main-inspection', { title: '主流程送检', tab: '派工', action: '送检', record: { ...lot, 已加工: craft },
      fields: [pick('送检目标','线检'), input('送检数量', 50)], paper: inspection, outcome: '50 件工序物料已送检，等待品质部接收。' })
    add('repair:assign', { title: '返修派工', tab: '派工', action: '返修', record: { ...lot, 原加工: person, 工艺: craft, 状态: '待返修' },
      fields: [{ ...choose, label: vendor ? worker : '返修工人' }], confirm: '确认派工', outcome: '剩余 50 件已一次派给' + person + '，无需分批。' })
    add('repair:result', { title: '返修录入', tab: '派工', action: '自检录入', record: { ...job, 状态: '过程返修' }, fields: results,
      outcome: '过程返修已录入。主流程返修必须复检。' })
    add('repair:return', { title: '返修复检', tab: '派工', action: '复检', record: { ...job, 状态: '主流程返修' },
      fields: [], paper: inspection, outcome: '50 件返修物料已送回原质检工序。' })
    const next = op === '打磨' ? '振机' : op === 'CNC' ? '钻床' : assembly ? '焊接' : '打磨'
    add('handoff:create', { title: '工序移料', tab: '物料', action: '移料', record: { ...lot, 已加工: craft },
      fields: [input('移料数量',50), pick('下一工序', next)], paper: { kind: 'operation_transfer', from: op, to: next, count: 50 },
      outcome: '已转为在单物料，等待' + next + '接收。' }, ['material:view'])
  }
  add('material:freeze-transfer', { title: '冻结转仓', tab: '物料', action: '冻结转仓', record: { ...lot, 状态: '已冻结' },
    fields: [qc()], paper: inspection, outcome: '50 件已全量送检，检验合格后可转入半成品仓。' }, ['material:view'])
  add('handoff:scrap-in', { title: '报废入库', tab: '物料', action: '报废入库', record: { ...lot, 数量: 2, 状态: '待报废' },
    fields: [pick('仓位', '报废仓')], paper: { kind: 'scrap_in', from: op, to: '报废仓', count: 2 }, outcome: '2 件已发往报废仓。' })
}
