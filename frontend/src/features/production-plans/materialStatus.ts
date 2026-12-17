export const ordinaryKinds = { requisition: '仓库领料', operation_transfer: '工序移料', warehouse_in: '合格入库', scrap_in: '报废入库' }
export const qcKinds = { inspection: '送检', passed_transfer: '合格回料', repair_transfer: '返修回料' }
export const kindLabels = { ...ordinaryKinds, ...qcKinds }
export const stateLabels = { unsent: '待发出', pending: '待接收', confirmed: '已接收', cancelled: '已取消' }
export const stateColors = { unsent: 'primary', pending: 'warning', confirmed: 'success', cancelled: 'info' } as const

export const qualityStatus: Record<string, string> = { passed: '合格', scrap: '报废', repair: '返修', unclassified: '未判定' }

export const workStatus: Record<string, string> = {
  idle: '空闲', processing: '加工中', pending_inspection: '待检', inspecting: '检验中',
  pending_repair: '待返修', pending_transfer: '加工中', pending_handoff: '待交接', pending_scrap: '待送报废仓',
}
