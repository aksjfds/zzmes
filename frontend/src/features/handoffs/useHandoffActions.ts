import { useAuthStore } from '@/app/stores/auth'
import type { MaterialDocument } from '@/features/inventory'

const receiveGrants: Record<MaterialDocument['document_type'], string> = {
  requisition: 'handoff:receive',
  operation_transfer: 'handoff:move-receive',
  warehouse_in: 'handoff:stock-receive',
  scrap_in: 'handoff:scrap-receive',
  inspection: 'qc:receive',
  return_transfer: 'return:receive',
}

// 服务端判断单据范围和经办人，页面同时核对当前账户的具体操作权限。
export function useHandoffActions() {
  const auth = useAuthStore()
  function hasReceiveGrant(row: MaterialDocument) {
    return auth.hasPermission(receiveGrants[row.document_type])
  }
  function canReceive(row: MaterialDocument) {
    return row.state === 'pending' && row.can_confirm && hasReceiveGrant(row)
  }
  function canCancel(row: MaterialDocument) {
    return row.state === 'pending' && row.can_cancel &&
      auth.hasPermission(['handoff:cancel', 'handoff:cancel-others', 'handoff:cancel-incoming'])
  }
  return { hasReceiveGrant, canReceive, canCancel }
}
