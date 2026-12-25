<script setup lang="ts">
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogFieldGrid, DialogSection, ComplexFormDialog, useConfirm } from '@/shared/dialog'
import { computed, reactive, ref } from 'vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import { PRODUCT_PERMISSIONS } from '@/app/permission/constants'
import { productEditionKey, productVersionStatusLabels, type ProductEdition, type ProductSummary } from '../domain/types'

const confirmAction = useConfirm()
const props = defineProps<{
  editions: ProductEdition[]
  selected: ProductSummary
  busy: boolean
  publishEdition: () => Promise<boolean>
  create: (version: string | null, edition: string, copyRoute: boolean) => Promise<boolean>
}>()
const emit = defineEmits<{ select: [edition: ProductEdition] }>()
const creating = ref<'version' | 'edition'>()
const draft = reactive({ version: '', edition: '', copy: true })
const selectedKey = computed(() => productEditionKey(props.selected))
const valid = computed(() => /^\d{2,}$/.test(draft.edition) && (creating.value === 'edition' || draft.version.trim()))

function open(kind: 'version' | 'edition') {
  creating.value = kind
  Object.assign(draft, { version: '', edition: kind === 'version' ? '01' : '', copy: true })
}

async function submit() {
  if (!valid.value || props.busy) return
  const version = creating.value === 'version' ? draft.version.trim() : null
  if (await props.create(version, draft.edition, draft.copy)) creating.value = undefined
}

async function publish() {
  await confirmAction({
    title: '发布版号', type: 'warning', confirmText: '确认发布',
    message: `确认发布 ${formatFactoryCode(props.selected)}？`,
    description: '发布后流程图锁定，修改须新建版号。',
    submit: props.publishEdition,
  })
}
</script>

<template>
  <DataTableCard>
    <template #title>版本与版号</template>
    <template #actions>
      <ElButton v-permission="PRODUCT_PERMISSIONS.version" :disabled="busy" @click="open('version')">新建版本</ElButton>
      <ElButton v-permission="PRODUCT_PERMISSIONS.edition" :disabled="busy" @click="open('edition')">新建版号</ElButton>
      <ElButton v-if="selected.state === 'draft'" v-permission="PRODUCT_PERMISSIONS.versionPublish"
        type="primary" :disabled="busy" @click="publish">发布版号</ElButton>
    </template>
    <ResizableTable width-key="engineering.editions" :data="editions" :row-key="productEditionKey" max-height="260">
      <ElTableColumn label="厂编" min-width="150" class-name="data-reference">
        <template #default="{ row }">{{ formatFactoryCode(row) }}</template>
      </ElTableColumn>
      <ElTableColumn label="状态">
        <template #default="{ row }">
          <ElTag size="small" :type="row.state === 'published' ? 'success' : 'warning'">
            {{ productVersionStatusLabels[(row as ProductEdition).state] }}
          </ElTag>
        </template>
      </ElTableColumn>
      <ElTableColumn label="操作" class-name="table-actions" :show-overflow-tooltip="false">
        <template #default="{ row }">
          <ElTag v-if="productEditionKey(row) === selectedKey">当前</ElTag>
          <ElButton v-else link :disabled="busy" @click="emit('select', row)">查看</ElButton>
        </template>
      </ElTableColumn>
    </ResizableTable>
  </DataTableCard>
  <ComplexFormDialog :model-value="!!creating" :title="creating === 'version' ? '新建版本' : '新建版号'" @closed="creating = undefined" size="complex" :busy="busy">
    <DialogSection title="工程版本">
      <p>来源：{{ formatFactoryCode(selected) }}</p>
      <ElForm label-position="top" :disabled="busy" @submit.prevent="submit">
        <DialogFieldGrid>
          <ElFormItem v-if="creating === 'version'" label="新版本（复制来源 BOM 和流程图）" required>
            <ElInput v-model="draft.version" maxlength="100" />
          </ElFormItem>
          <ElFormItem label="新版号" required>
            <ElInput v-model="draft.edition" maxlength="100" placeholder="至少两位数字，如 02" />
          </ElFormItem>
          <ElCheckbox v-if="creating === 'edition'" v-model="draft.copy">复制当前流程图</ElCheckbox>
        </DialogFieldGrid>
      </ElForm>
    </DialogSection>
    <template #footer>
      <ElButton type="primary" :disabled="!valid" :loading="busy" @click="submit">创建草稿</ElButton>
    </template>
  </ComplexFormDialog>
</template>
