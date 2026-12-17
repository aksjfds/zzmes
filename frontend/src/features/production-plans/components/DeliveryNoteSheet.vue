<script setup lang="ts">
import { formatBusinessDateTime } from '@/shared/format/dateTime'
import type { deliveryNote } from '../api/salesDispatch'

defineProps<{ note: ReturnType<typeof deliveryNote> }>()
</script>

<template>
  <article>
    <h1>送货单</h1>
    <header>
      <span>客户　{{ note.customer }}</span>
      <span>送货单号　{{ note.no }}</span>
      <span>客户单号　{{ note.orderNo }}</span>
      <span>开单日期　{{ formatBusinessDateTime(note.createdAt).slice(0, 10) }}</span>
    </header>
    <table>
      <thead><tr><th>订单行</th><th>客编</th><th>送货数量（件）</th></tr></thead>
      <tbody>
        <tr v-for="item in note.items" :key="item.lineNo">
          <td>{{ item.lineNo }}</td><td>{{ item.code }}</td><td>{{ item.quantity }}</td>
        </tr>
        <tr><th colspan="2">合计</th><th>{{ note.items.reduce((sum, item) => sum + item.quantity, 0) }}</th></tr>
      </tbody>
    </table>
    <footer><span>收货人签字　____________</span><span>签收日期　____________</span></footer>
  </article>
</template>

<style scoped>
article { background: #fff; color: #111; padding: 12px; font: 14px/1.6 Arial, 'Microsoft YaHei', sans-serif; overflow-wrap: anywhere; }
h1 { margin: 0 0 20px; font-size: 24px; text-align: center; letter-spacing: .25em; }
header { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 20px; margin-bottom: 16px; break-after: avoid; }
table { width: 100%; border-collapse: collapse; }
th, td { border: 1px solid #333; padding: 9px 12px; text-align: left; }
thead th:first-child { width: 16%; }
tr > :last-child { width: 28%; text-align: right; }
tr, footer { break-inside: avoid; }
footer { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 16px; margin-top: 36px; }
@media print { article { padding: 0; } }
</style>
