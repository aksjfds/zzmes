<script setup lang="ts">
import { orderStatusLabels } from '@/features/customer-orders'
import { computed, ref } from 'vue'
import { useAuthStore } from '@/stores/auth'
import type { Shipment } from '../api/salesDispatch'
import ConfirmShipmentDialog from './ConfirmShipmentDialog.vue'
import ProductionDocumentPrintDialog from './ProductionDocumentPrintDialog.vue'

const props = defineProps<{ row: Shipment; card?: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const auth = useAuthStore()
const canReadDocument = computed(() => auth.hasPermission(['sales:view', 'sales:records']))
const pendingConfirmation = computed(() => props.row.state === 'pending' && auth.hasPermission('warehouse:sales-confirm'))
const documentInDialog = computed(() => props.card && pendingConfirmation.value && props.row.order_status === 'published')
const shipment = ref<Shipment>()
const documentNo = ref('')
</script>

<template>
  <ElButton v-if="canReadDocument && !documentInDialog" link type="primary" @click="documentNo = row.no">单据</ElButton>
  <template v-if="pendingConfirmation">
    <span v-if="row.order_status !== 'published'">订单{{ orderStatusLabels[row.order_status] }}</span>
    <ElButton v-else :link="!card" type="primary" @click="shipment = row">确认出库</ElButton>
  </template>
  <ConfirmShipmentDialog v-if="shipment" :shipment="shipment" @close="shipment = undefined" @saved="shipment = undefined; emit('changed')">
    <template v-if="canReadDocument && documentInDialog" #document="{ saving }">
      <ElButton plain type="primary" :disabled="saving" @click="documentNo = row.no">单据</ElButton>
    </template>
  </ConfirmShipmentDialog>
  <ProductionDocumentPrintDialog v-if="documentNo" title="销售出库单" @closed="documentNo = ''"
    kind="sales_shipment" :number="documentNo" />
</template>
