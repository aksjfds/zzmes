<script setup lang="ts">
import { DetailDialog } from '@/shared/dialog'
import { orderStatusLabels } from '@/features/customer-orders'
import { ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import type { Shipment } from '../api/salesDispatch'
import ConfirmShipmentDialog from './ConfirmShipmentDialog.vue'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'

defineProps<{ row: Shipment; card?: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const auth = useAuthStore()
const canReadDocument = auth.hasPermission(['sales:view', 'document:print', 'handoff:view', 'handoff:history', 'department:work-order:view',
  'qc:history', 'qc:inspect', 'qc:reinspect', 'plan:view'])
const shipment = ref<Shipment>()
const documentNo = ref('')
</script>

<template>
  <ElButton v-if="canReadDocument" link type="primary" @click="documentNo = row.no">单据</ElButton>
  <template v-if="auth.hasPermission('warehouse:sales-confirm')">
    <template v-if="row.state === 'pending'">
      <span v-if="row.order_status !== 'published'">订单{{ orderStatusLabels[row.order_status] }}</span>
      <ElButton v-else-if="auth.hasPermission('stock:view')" :link="!card" type="primary" @click="shipment = row">确认出库</ElButton>
      <span v-else>需库存查看权限</span>
    </template>
  </template>
  <ConfirmShipmentDialog v-if="shipment" :shipment="shipment" @close="shipment = undefined" @saved="shipment = undefined; emit('changed')" />
  <DetailDialog v-if="documentNo" title="销售出库单" @closed="documentNo = ''" size="lg">
    <ProductionDocumentPrintDialog kind="sales_shipment" :number="documentNo" />
  </DetailDialog>
</template>
