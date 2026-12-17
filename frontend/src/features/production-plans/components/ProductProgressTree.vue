<script setup lang="ts">
import { computed, ref } from 'vue'
import { departmentNames } from '@/features/production-departments'
import type { ProgressItem } from '../api/progress'

const props = defineProps<{ item: ProgressItem }>()
const expanded = ref(false)
const percentage = computed(() => {
  if (props.item.quantity <= 0) return 0
  return Math.min(100, Math.floor(props.item.completed_quantity * 10000 / props.item.quantity) / 100)
})
</script>

<template>
  <section>
    <button class="summary" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
      <strong>{{ item.product_code }} · {{ item.version }} / {{ item.edition }}</strong>
      <span>{{ item.item_kind === 'part' ? '配件 ' + item.part_code : '成品' }}{{ item.frozen ? ' · 已冻结' : '' }}</span>
      <span>合格实收 {{ item.completed_quantity }} / {{ item.quantity }}</span>
      <ElProgress :percentage="percentage" :status="percentage >= 100 ? 'success' : undefined" />
      <span class="toggle">{{ expanded ? '收起' : '展开' }} {{ item.tasks.length }} 项工序</span>
    </button>
    <div v-if="expanded" class="details">
      <ElTable :data="item.tasks" row-key="id" empty-text="暂无工序任务" stripe>
        <ElTableColumn label="部门"><template #default="{ row }">{{ departmentNames[row.department_code] }}</template></ElTableColumn>
        <ElTableColumn label="物料" min-width="170">
          <template #default="{ row }">{{ row.item_code }} · {{ row.item_name }}</template>
        </ElTableColumn>
        <ElTableColumn prop="task_quantity" label="任务量" width="95" />
        <ElTableColumn prop="metrics.completed_quantity" label="完成量" width="95" />
        <ElTableColumn label="交料日期" width="120">
          <template #default="{ row }">{{ row.due_date || '未安排' }}</template>
        </ElTableColumn>
      </ElTable>
      <h4>合格入库记录（含中间入库）</h4>
      <ElTable :data="item.warehouse_receipts" empty-text="暂无合格入库">
        <ElTableColumn prop="warehouse_code" label="仓位" />
        <ElTableColumn prop="source_item_code" label="发出物料" />
        <ElTableColumn prop="target_item_code" label="实收物料" />
        <ElTableColumn prop="quantity" label="实收量" />
      </ElTable>
    </div>
  </section>
</template>

<style scoped>
section { border-top: 1px solid var(--erp-border); }
.summary { display: grid; grid-template-columns: 1.3fr 1fr 1fr minmax(165px, 1fr) auto; align-items: center; text-align: left; gap: 12px; padding: 16px 18px; border: none; width: 100%; background: var(--erp-surface); color: var(--erp-text); font: inherit; overflow-wrap: anywhere; cursor: pointer; }
.summary:hover { background: var(--erp-primary-soft); }
.toggle { color: var(--erp-primary); }
.details { padding: 0 18px 18px; }
@media (max-width: 850px) { .summary { grid-template-columns: 1fr 1fr; } }
</style>
