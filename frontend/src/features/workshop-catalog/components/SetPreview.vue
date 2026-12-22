<script setup lang="ts">
import { DialogSummary, DialogTable } from '@/shared/dialog'
import type { SetMember, SetScope } from '../processSets'

defineProps<{ product: string; scope: SetScope; version: string; members: SetMember[]; taskProduct?: string }>()
</script>
<template>
  <DialogSummary :items="taskProduct ? { 路线版本: version } : { 厂编: product.trim(), 适用范围: scope.label, 路线版本: version }" />
  <DialogTable title="加工工艺" :rows="members" row-key="key" max-height="45vh">
    <ElTableColumn type="index" label="步骤" width="65" />
    <ElTableColumn label="工艺" min-width="155">
      <template #default="{ row }">{{ row.process.name }}（{{ row.process.code }}）</template>
    </ElTableColumn>
    <ElTableColumn prop="process.workshop_name" label="车间" />
    <ElTableColumn label="单价"><template #default="{ row }">{{ row.price }}</template></ElTableColumn>
  </DialogTable>
  <p>工艺和单价创建后锁定，修改须新建版本。</p>
  <p v-if="taskProduct">新版本将自动选中，保存配置后生效。</p>
</template>
