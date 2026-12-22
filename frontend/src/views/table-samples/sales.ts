import { date, due, order, orderColumns, product, table, time } from './sample'

const items = ['CL-8739-GD', 'CL-8739-SV']
const lineColumns = '订单行|客编|已发货 / 订单数'
const stockColumns = '仓位|厂编|产品'
const stock = ['成品仓', 'Z8739-B01', '手袋扣']
const qty = [150, 30]
const shipment = table('出库明细', '订单行|客编|仓位|厂编|数量',
  items.map((code, i) => [i + 1, code, '成品仓', 'Z8739-B01', qty[i]!]))
const allocation = items.map((_, i) => table('可划拨库存', stockColumns + '|可划拨|操作', [
  [...stock, i ? 120 : 280, '划拨'],
]))
export const sales = [
  table('成品库存', stockColumns + '|库存 / 占用|可用', [
    [...stock, '300 / 20', 280], ['成品仓', 'Z8802-A01', '双针日字扣', '120 / 0', 120],
  ]),
  table('销售出库', '出库单号|客户单号|客户|出库数量|状态|开单时间|出库时间|操作', [
    ['S-TEST-001', order, 'Celine', 180, '已出库', time, '2026-12-14 10:00', '单据'],
    ['S-TEST-002', order, 'Celine', 50, '待出库', time, '—', '单据'],
  ], [shipment, table(shipment.title, shipment.columns.join('|'), [[1, items[0]!, '成品仓', 'Z8739-B01', 50]])]),
  table('客户订单', orderColumns + '|操作', [
    [order, 'Celine', date, due, '已发布', '销售出库'],
    ['SO-TEST-003', 'Celine', date, due, '已完成', ''],
  ], [
    table('销售订单明细', lineColumns, [
      [1, items[0]!, '150 / 1500'], [2, items[1]!, '30 / 500'],
    ]),
    table('销售订单明细', lineColumns, [[1, items[0]!, '120 / 120']]),
  ], 'sales.orders'),
  table('出库记录 · 含发货方', '出库单号|客户单号|客户|发货方|出库数量|状态|开单时间|出库时间|操作', [
    ['S-TEST-003', order, 'Celine', '东莞工厂', 180, '已出库', time, '2026-12-14 10:00', '单据'],
  ], [shipment]),
  table('订单划拨', '订单行|客编|备注|未交|本次划拨',
    items.map((code, i) => [i + 1, code, i ? '银色' : '金色', i ? 500 : 1500, qty[i]!]), allocation),
  table('划拨明细', '订单行|客编|仓位|厂编|出库数|操作',
    items.map((code, i) => [i + 1, code, '成品仓', 'Z8739-B01', qty[i]!, '移除'])),
  table('确认出库', '订单行|客编|厂编|仓位|应出库|可出库',
    items.map((code, i) => [i + 1, code, product, '成品仓', qty[i]!, i ? 120 : 280])),
]
