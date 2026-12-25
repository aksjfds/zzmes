<script setup lang="ts">
import { ref, watch } from 'vue'
import { CustomerOrdersCard, type CustomerOrder } from '@/features/customer-orders'
import { useAuthStore } from '@/stores/auth'
import PageHeader from '@/shared/layout/PageHeader.vue'
import FinishedStocksCard from '../components/FinishedStocksCard.vue'
import SalesDispatchRecordsCard from '../components/SalesDispatchRecordsCard.vue'
import CreateShipmentDialog from '../components/CreateShipmentDialog.vue'
import DepartmentLedgerPanel from '../components/DepartmentLedgerPanel.vue'

const auth = useAuthStore()
const canViewRecords = auth.hasPermission(['sales:view', 'sales:records'])
const tab = ref(auth.hasPermission('sales:stock') ? 'stocks'
  : canViewRecords ? 'records' : auth.hasPermission('order:view') ? 'orders' : 'ledger')
const selected = ref<CustomerOrder>()
const revision = ref(0)
const ledgerRevision = ref(0), ledgerVersion = ref(0)
const ordersRevision = ref(0)

// 隐藏页签在下次显示时再刷新。
const stocksVersion = ref(0), ordersVersion = ref(0), recordsVersion = ref(0)
watch([tab, revision, ordersRevision, ledgerRevision], () => {
  if (tab.value === 'ledger') ledgerVersion.value = ledgerRevision.value
  if (tab.value === 'stocks') stocksVersion.value = revision.value
  if (tab.value === 'orders') ordersVersion.value = revision.value
  if (tab.value === 'records') recordsVersion.value = revision.value + ordersRevision.value
})

function saved() {
  selected.value = undefined
  revision.value++
  ledgerRevision.value++
  if (canViewRecords) tab.value = 'records'
}
</script>
<template>
  <main class="sales-page">
    <PageHeader :section-name="auth.user?.department_code === 'warehouse' ? '仓库部' : '业务部'"
      :page-title="auth.user?.role === 'business' ? '工作台' : '销售出库'" />
    <ElTabs v-model="tab" class="workspace-tabs">
      <ElTabPane v-if="auth.hasPermission('sales:stock')" label="成品库存" name="stocks" lazy>
        <FinishedStocksCard :refresh-version="stocksVersion" />
      </ElTabPane>
      <ElTabPane v-if="auth.hasPermission('order:view')" label="客户订单" name="orders" lazy>
        <CustomerOrdersCard :refresh-version="ordersVersion" @changed="ordersRevision++" @created="ledgerRevision++">
          <template v-if="auth.hasPermission('sales:add')" #order-actions="{ order }">
            <ElButton link type="primary" :disabled="order.status !== 'published' || !order.items.some((item: CustomerOrder['items'][number]) => item.delivered_quantity < item.quantity)" @click="selected = order">销售出库</ElButton>
          </template>
        </CustomerOrdersCard>
      </ElTabPane>
      <ElTabPane v-if="canViewRecords" label="出库记录" name="records" lazy>
        <SalesDispatchRecordsCard :refresh-version="recordsVersion" @changed="saved" />
      </ElTabPane>
      <ElTabPane v-if="auth.hasPermission('sales:ledger')" label="操作流水" name="ledger" lazy>
        <DepartmentLedgerPanel :refresh-version="ledgerVersion" @reversed="revision++" />
      </ElTabPane>
    </ElTabs>
    <CreateShipmentDialog v-if="selected" :order="selected" @close="selected = undefined" @saved="saved" />
  </main>
</template>
<style scoped>
.sales-page { padding: 32px; background: var(--erp-bg); min-width: 0; }
@media (max-width: 760px) { .sales-page { padding: 24px 16px; } }
</style>
