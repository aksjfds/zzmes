import { PRODUCT_PERMISSIONS as engineering } from '@/app/permission/constants'
import { count, input, pick, product, stock, task, type Context, type Field } from './model'

const date = (label: string, offset: number): Field => {
  const day = new Date()
  day.setDate(day.getDate() + offset)
  return { label, value: [day.getFullYear(), String(day.getMonth()+1).padStart(2,'0'), String(day.getDate()).padStart(2,'0')].join('-'), widget: 'date' }
}
const customer = () => pick('客户', 'Celine', '示例客户')
const order = { 订单号: 'SO-001', 客户: 'Celine', 客编: 'CL-01', 订单数: 100 }
const factory = () => pick('厂编', product, 'Z8739-A01')
export function products({ add }: Context) {
  const tab = '工程资料'
  const record = { 厂编: product, 品名: '金属扣', 状态: '草稿' }
  add(engineering.add, { title: '新建工程产品', tab, action: '新建产品', header: true, record: { 项目: '金属扣样品' },
    fields: [input('厂编','Z8739'), input('产品名称','金属扣'), input('表面效果编号','B'), input('表面效果','哑光黑'), input('版本','01')], outcome: 'Z8739-B01 已保存为草稿。' })
  add(engineering.edit, { title: '编辑产品', tab, action: '编辑资料', record, fields: [input('产品名称','方形金属扣'), input('表面效果','哑光黑')], outcome: '基础信息已更新。' })
  add(engineering.codes, { title: '维护客编', tab, action: '编辑客编', record, fields: [customer(), input('客编','CL-01')], outcome: '已保存客户与厂编的对应关系。' })
  add(engineering.customerAdd, { title: '新增客户', tab, action: '新增客户', record, fields: [input('客户名称','Celine')], outcome: '可在编辑客编时选择该客户。' })
  add(engineering.bom, { title: '维护配件', tab: '配件', action: '编辑配件', record,
    fields: [input('配件厂编','Z8739-01'), input('配件名称','主体'), input('用量',1)], outcome: 'BOM 已加入主体，每件用量 1。' })
  add(engineering.assemblyBom, { title: '装配体配件用量', tab: '装配体', action: '编辑', record,
    fields: [pick('配件','过桥','主体'), input('用量',2)], outcome: '每套需要 2 个过桥，装配 30 套需投入 60 个。' })
  add(engineering.flowEdit, { title: '配置工艺流程图', tab: '流程图', action: '编辑', record,
    fields: [{ label: '连接节点', value: '冲压 → 线检 → 入库', widget: 'graph' }], confirm: '保存草稿', outcome: '主体路线已保存，发布前请核对质检和入库节点。' })
  add(engineering.finishing, { title: '新建表面效果', tab: '表面效果与版本', action: '新建表面效果', record: { ...record, 状态: '已发布' },
    fields: [input('表面效果编号','C'), input('表面效果','亮银'), input('新版本','01')], outcome: 'Z8739-C01 已保存为草稿。' })
  add(engineering.version, { title: '新建版本', tab: '表面效果与版本', action: '新建版本', record: { ...record, 状态: '已发布' },
    fields: [input('新版本','02')], outcome: 'Z8739-B02 已保存为草稿。' })
  add(engineering.versionPublish, { title: '发布工程产品', tab: '表面效果与版本', action: '发布', record: { ...record, 流程图: '校验通过' },
    fields: [], confirm: '确认发布', outcome: 'Z8739-B01 已发布，可用于计划。' })
}

export function orders({ add, user }: Context) {
  const tab = '客户订单'
  if (user.role !== 'business') {
    add('order:add', { title: '录入客户订单', tab, action: '录入订单', header: true, record: { 客户: 'Celine' },
      fields: [customer(), input('客户单号','SO-001'), date('下单日期',0), date('交货日期',14), input('客编','CL-01'), input('订单数',100)], confirm: '保存草稿',
      outcome: 'SO-001 已保存为草稿，发布后可创建计划和销售出库。' })
    add('order:edit', { title: '编辑客户订单', tab, action: '编辑', record: { ...order, 状态: '草稿' }, fields: [count(120)], outcome: '已将订单数量更新为 120 件。' })
    for (const [key,action,status,to] of [['publish','发布','草稿','已发布'],['cancel','取消','已发布','已取消'],['close','结单','已完成','已结单']] as const)
      add('order:' + key, { title: action + '客户订单', tab, action, record: { ...order, 状态: status }, fields: [],
        confirm: '确认' + action, outcome: '订单 SO-001 ' + to + '。' })
  }
  add('sales:add', { title: '销售出库', tab, action: '销售出库', record: { ...order, 状态: '已发布' },
    fields: [{ label: '选择库存', value: 'Z8739-B01、Z8739-B02', widget: 'stock' }, input('B01 出库数',30), input('B02 出库数',20)],
    paper: { kind: 'sale', from: '成品仓1', to: 'Celine', count: 50 }, confirm: '确认开单',
    outcome: '50 件已划拨到 SO-001 第一行，待仓库确认出库后才扣库存、记交货。' }, ['order:view'])
}

export function planning({ add }: Context) {
  add('plan:add', { title: '创建生产计划', tab: '客户订单', action: '创建计划', record: { ...order, 状态: '已发布' },
    fields: [factory(), count(100), date('交料日期',10)], confirm: '创建计划', outcome: '生产计划已保存为草稿，发布后可排产。' }, ['order:view','plan:view'])
  add('preparation:add', { title: '创建备料计划', tab: '备料计划', action: '创建计划', header: true, record: stock,
    fields: [factory(), pick('物料','主体','成品'), count(100), date('交料日期',7)], confirm: '创建计划', outcome: '已创建 100 件主体的备料计划。' }, ['preparation:view'])
  for (const prefix of ['plan','preparation']) {
    const tab = prefix === 'plan' ? '生产计划' : '备料计划'
    const record = { ...task, 计划号: prefix === 'plan' ? 'P-001' : 'BP-001' }
    for (const [key, action, status, to] of [['edit','编辑','草稿','已更新'],['confirm','发布','草稿','已发布'],
      ['unconfirm','撤回发布','已发布','已退回草稿'],['cancel','取消计划','草稿','已取消'],['complete','完成','已发布','已完成']] as const)
      add(prefix + ':' + key, { title: action === '取消计划' ? '取消' + tab : action + tab, tab, action,
        record: { ...record, 状态: status }, fields: key === 'edit' ? [count(120)] : [],
        confirm: key === 'edit' ? '保存' : action, outcome: tab + to + '。' }, [prefix + ':view'])
  }
  add('plan:schedule', { title: '工序排产', tab: '生产计划', action: '排产', record: { ...task, 状态: '已发布' },
    fields: [pick('工序','打磨','振机'), date('交料日期',5)], confirm: '确认排产', outcome: '已保存打磨工序的交料日期。' }, ['plan:tasks'])
  for (const freeze of [true,false]) {
    const action = freeze ? '冻结' : '解冻'
    add(freeze ? 'plan:freeze' : 'plan:unfreeze', { title: action + '计划明细', tab: '生产计划', expanded: true, action,
      record: { ...task, 状态: freeze ? '已发布' : '已冻结' }, fields: [], confirm: '确认' + action,
      outcome: freeze ? '该明细已冻结，停止新增派工。已有单据可以收尾，其他明细不受影响。' : '该明细已解冻，可继续生产。' }, ['plan:view'])
  }
}
