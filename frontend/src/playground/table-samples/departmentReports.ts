// 仅用于 /test。相同的订单、出库记录和质检数量在各视图间复用。
export type ReportRow = Record<string, string | number>
export type PreviewReport = {
  department: string; title: string; date: string; columns: string[]; rows: ReportRow[]
}

const products = [
  ['Z8739-B01', '手袋扣', 'Celine', 'CL-3028'],
  ['Z8912-A02', '旋转锁扣', 'Loewe', 'LW-0182'],
  ['Z9026-C01', '方形针扣', 'Coach', 'CO-0635'],
  ['Z8937-B01', '拱形提环', 'Celine', 'CL-3990'],
  ['Z8851-A01', '马蹄扣', 'Longchamp', 'LC-7051'],
  ['Z9018-B02', '链条扣', 'Coach', 'CO-0876'],
] as const
const workers = ['李文辉', '陈晓玲', '刘志远', '何秀兰', '周志强', '林小敏']
const suppliers = ['恒辉五金', '鸿达表面处理', '永盛精工', '华丰电镀']
const crafts: Record<string, string[]> = {
  冲压: ['冲切', '冲孔'], CNC: ['粗加工', '精加工'], NC: ['车削'], 钻床: ['钻孔'],
  打磨: ['粗光', '砂机', '表面清光'], 振机: ['振光'], 装配: ['组装'], 焊接: ['点焊'],
  外发: ['外发蚀字', '外发填油', '外发电镀', '外发抛光', '外发CNC', '外发滴胶', '外发包胶'],
}
const qc = ['IQC', 'IPQC', 'FQC', 'OQC', '线检']
const shops: Record<string, string[]> = {
  冲压部: ['冲压'], 机加部: ['CNC', 'NC', '钻床'], 表面处理部: ['打磨', '振机'],
  组装部: ['装配', '焊接'], 委外部: ['外发'], 品质部: qc,
}
const day = (offset: number) => new Date(Date.UTC(2026, 11, 14 + offset)).toISOString().slice(0, 10)
const pick = <T>(values: readonly T[], i: number) => values[i % values.length]!
const facts = Array.from({ length: 15 }, (_, i) => {
  const [code, name, 客户, 客编] = pick(products, i)
  const no = String(135 - i)
  const 厂编 = code + '\n' + name
  const 物料 = code.split('-')[0] + '-01 · 主体'
  const 订单数 = pick([2000, 1200, 800, 1500, 3000], i)
  const 已入库 = 订单数 - pick([400, 0, 200, 300], i)
  const 已发货 = 已入库 - pick([100, 200, 0], i)
  const 数量 = pick([500, 320, 240, 600, 400, 260, 450], i)
  const 返修 = pick([8, 0, 12, 6, 3], i)
  const 报废 = pick([2, 0, 1], i)
  const 合格 = 数量 - 返修 - 报废
  const 日期 = day(-i)
  const 客户单号 = 'PO-2612-' + no
  const 计划号 = 'P-2612-' + no
  return { i, no, 日期, 厂编, 物料, 客户, 客编, 客户单号, 计划号, 数量, 合格, 返修, 报废,
    订单数, 已入库, 已发货, 交货日期: day(12 - i), 交料日期: day(6 - i) }
})
type Fact = typeof facts[number]
const list: PreviewReport[] = []
function add(department: string, title: string, columns: string, rows: ReportRow[]) {
  const keys = columns.split(' ')
  if (rows.some(row => keys.some(key => row[key] == null))) throw new Error(title + '样例缺少字段')
  list.push({ department, title, columns: keys, date: keys[0]!, rows })
}

const orders = facts.map(f => ({ ...f, 未交: f.订单数 - f.已发货, 计划数: f.订单数 }))
add('业务部', '客户订单表', '交货日期 客户 客户单号 客编 厂编 订单数 已发货 未交', orders)
const sales = facts.map(f => ({ ...f, 出库时间: f.日期 + ' 15:30', 出库单号: 'XS-12' + f.no, 仓位: '成品仓' }))
add('业务部', '销售出库表', '出库时间 出库单号 客户 客户单号 客编 厂编 已发货', sales)
add('PMC', '客户订单进度表', '交货日期 客户 客户单号 厂编 订单数 计划数 已入库 已发货 未交', orders)

const progress = facts.flatMap(f => {
  const extra = f.i % 4 === 0 ? 40 : 0
  const row = { ...f, 来源计划: '—', 计划数: f.订单数, 冲压: f.订单数, 机加: Math.min(f.订单数, f.已入库 + 200),
    打磨: Math.min(f.订单数, f.已入库 + 100), 装配: f.已入库, 已入库: f.已入库 - extra }
  return extra ? [row, { ...f, 计划号: 'P-26B-' + f.no, 来源计划: f.计划号,
    计划数: extra, 冲压: extra, 机加: extra, 打磨: extra, 装配: extra, 已入库: extra }] : [row]
})
add('PMC', '生产计划进度表', '交货日期 计划号 来源计划 厂编 计划数 冲压 机加 打磨 装配 已入库', progress)
add('PMC', '备料计划进度表', '交料日期 计划号 厂编 物料 计划数 冲压 IQC 已入库', facts.map(f => ({
  ...f, 计划号: 'B-2612-' + f.no, 计划数: f.数量, 冲压: f.数量, IQC: f.合格, 已入库: f.合格 - f.i % 3 * 20,
})))
const tasks: ReportRow[] = []
function task(f: Fact, 工序: string, index: number) {
  const 工艺 = pick(crafts[工序] ?? [工序], index)
  const cents = pick([28, 35, 60, 45, 18], index)
  return { ...f, 工序, 工艺, 工人: pick(workers, index), 加工商: pick(suppliers, index),
    单价: cents / 100, 计件数: f.合格, 金额: cents * f.合格 / 100, 返修工人: pick(workers, index + 1),
    复检合格: Math.max(0, f.返修 - 1), 复检报废: Math.min(1, f.返修),
    遗失: index % 3 }
}
function hourly(row: Fact & { 工人: string; 质检员?: string }) {
  const 工时 = pick([7.5, 8, 6.25, 4, 5.5, 7, 6.75], row.i)
  const 时薪 = pick([26, 25, 28, 30, 24, 27], workers.indexOf(row.质检员 ?? row.工人))
  return { ...row, 工时, 时薪, 金额: 工时 * 时薪 }
}
for (const [department, operations] of Object.entries(shops)) {
  const rows = facts.map((f, i) => task(f, pick(operations, i), Math.floor(i / operations.length)))
  tasks.push(...rows.map(r => ({ ...r, 部门: department, 任务数: r.数量, 完成数: r.合格, 未完成: r.数量 - r.合格 })))
  const outsourced = department === '委外部'
  const quality = department === '品质部'
  if (department === '冲压部') {
    add(department, '出料表', '日期 计划号 厂编 物料 计划数 投料 直接出料 剩余', rows.map(r => ({
      ...r, 计划数: r.订单数, 投料: r.数量, 直接出料: 100, 剩余: r.订单数 - r.数量 - 100,
    })))
  }
  if (quality) {
    const inspected = rows.map(r => ({ ...r, 送检单号: 'SJ-12' + r.no, 送检工序: pick(['冲压', 'NC', '装配', '振机', '打磨'], r.i),
      送检: r.数量 + r.遗失, 实收: r.数量, 质检员: pick(workers, r.i) }))
    add(department, '质检表', '日期 送检单号 送检工序 工序 厂编 物料 送检 实收 合格 返修 报废 遗失', inspected)
    add(department, '派检表', '日期 工序 质检员 送检单号 厂编 物料 派检数 合格 返修 报废', inspected.map(r => ({ ...r, 派检数: r.数量 })))
    add(department, '计件表', '日期 工序 质检员 厂编 物料 检验数 单价 金额', inspected.map(r => ({
      ...r, 检验数: r.数量, 单价: 0.05, 金额: r.数量 * 5 / 100,
    })))
    add(department, '计时表', '日期 工序 质检员 送检单号 厂编 物料 工时 时薪 金额', inspected.map(hourly))
  } else {
    const owner = outsourced ? '加工商' : '工人'
    const scope = operations.length > 1 ? '工序 ' : ''
    const quantity = outsourced ? '外发数' : '派工数'
    add(department, outsourced ? '委外表' : '派工表',
      '日期 计划号 厂编 物料 ' + scope + owner + ' 工艺 ' + quantity + ' 合格 返修 报废',
      rows.map(r => ({ ...r, [quantity]: r.数量 })))
    add(department, outsourced ? '委外结算表' : '计件表',
      '日期 ' + scope + owner + ' 厂编 物料 工艺 单价 计件数 金额', rows)
    if (!outsourced) add(department, '计时表', '日期 ' + scope + '工人 计划号 厂编 物料 工艺 工时 时薪 金额', rows.map(hourly))
    if (department !== '冲压部') {
      const assembly = department === '组装部'
      add(department, '返修表', '日期 计划号 厂编 ' + scope + (outsourced ? '加工商' : '原工人 返修工人')
        + ' 返修 ' + (assembly ? '更换配件 旧件报废 ' : '') + '复检合格 复检报废',
      rows.filter(r => r.返修).map(r => ({ ...r, 原工人: r.工人, 更换配件: r.工序 === '装配' ? '插销' : '—',
        旧件报废: r.工序 === '装配' ? r.返修 : 0 })))
    }
    if (department === '组装部') {
      add(department, '配件消耗表', '日期 计划号 厂编 装配数 配件 单件用量 投入 换件 消耗', rows.filter(r => r.工序 === '装配')
        .flatMap(r => ['主体', '插销'].map((配件, i) => {
          const 投入 = r.数量 * (i + 1)
          const 换件 = i ? r.返修 : 0
          return { ...r, 装配数: r.数量, 配件, 单件用量: i + 1, 投入, 换件, 消耗: 投入 + 换件 }
        })))
    }
  }
}
add('PMC', '部门生产进度表', '交料日期 部门 工序 计划号 厂编 物料 任务数 完成数 未完成', tasks)

const warehouse = facts.map(f => {
  const 期初 = 600 + f.i * 20
  const 入库 = f.合格
  const 出库 = f.数量 - 50
  const 转入 = f.i % 2 ? 30 : 0
  const 转出 = f.i % 2 ? 0 : 25
  return { ...f, 仓位: pick(['胚料仓', '半成品仓'], f.i), 期初, 入库, 出库, 转入, 转出,
    期末: 期初 + 入库 + 转入 - 出库 - 转出, 来源: f.i % 2 ? 'OQC' : 'IQC', 领料工序: f.i % 2 ? '装配' : 'CNC',
    申请数: f.数量, 发料数: 出库, 实收: 出库 - f.i % 2, 遗失: f.i % 2 }
})
add('仓库部', '库存收发表', '日期 仓位 厂编 物料 期初 入库 出库 转入 转出 期末', warehouse)
add('仓库部', '入库表', '日期 仓位 来源 厂编 物料 入库', warehouse)
add('仓库部', '发料表', '日期 仓位 领料工序 厂编 物料 申请数 发料数 实收 遗失', warehouse)
add('仓库部', '外购入库表', '日期 采购单号 厂编 物料 采购数 接收 实收 退货', facts.map(f => ({
  ...f, 采购单号: 'CG-12' + f.no, 物料: f.厂编.split('-')[0] + '-02 · 过桥',
  采购数: f.数量 + 100, 接收: f.数量, 实收: f.数量 - f.报废, 退货: f.报废,
})))
add('仓库部', '销售出库表', '出库时间 出库单号 客户 客户单号 仓位 厂编 已发货', sales)

export const departments = ['业务部', 'PMC', ...Object.keys(shops), '仓库部'].map(name => ({
  name, reports: list.filter(item => item.department === name),
}))
