<script setup lang="ts">
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { DialogFieldGrid, DialogSection, ComplexFormDialog, useConfirm } from '@/shared/dialog'
import { computed, reactive, ref } from 'vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { PRODUCT_PERMISSIONS } from '@/app/permission/constants'
import { productVersionKey, productVersionStatusLabels, type ProductFinishing, type ProductVersion, type ProductSummary } from '../domain/types'

const confirmAction = useConfirm()
const props = defineProps<{
  versions: ProductVersion[]
  selected: ProductSummary
  busy: boolean
  publishVersion: () => Promise<boolean>
  create: (finishing: ProductFinishing | null, version: string, copyRoute: boolean) => Promise<boolean>
}>()
const emit = defineEmits<{ select: [version: ProductVersion] }>()
const creating = ref<'finishing' | 'version'>()
const draft = reactive({ finishing_code: '', finishing_name: '', version: '', copy: true })
const selectedKey = computed(() => productVersionKey(props.selected))
const valid = computed(() => /^\d{2,}$/.test(draft.version)
  && (creating.value === 'version' || !!(draft.finishing_code.trim() && draft.finishing_name.trim())))

function selectVersion(key: string) {
  const target = props.versions.find(item => productVersionKey(item) === key)
  if (target && !props.busy && key !== selectedKey.value) emit('select', target)
}

function open(kind: 'finishing' | 'version') {
  creating.value = kind
  Object.assign(draft, { finishing_code: '', finishing_name: '', version: kind === 'finishing' ? '01' : '', copy: true })
}

async function submit() {
  if (!valid.value || props.busy) return
  const finishing = creating.value === 'finishing'
    ? { finishing_code: draft.finishing_code.trim(), finishing_name: draft.finishing_name.trim() } : null
  if (await props.create(finishing, draft.version, draft.copy)) creating.value = undefined
}

async function publish() {
  await confirmAction({
    title: '发布版本', type: 'warning', confirmText: '确认发布',
    message: `确认发布 ${formatFactoryCode(props.selected)}？`,
    description: '发布后流程图锁定，修改须新建版本。',
    submit: props.publishVersion,
  })
}
</script>

<template>
  <DataTableCard>
    <template #title>
      <span class="version-heading">
        <span>{{ formatFactoryCode(selected) }}</span>
        <ElTag :type="selected.state === 'published' ? 'success' : 'warning'">
          {{ productVersionStatusLabels[selected.state] }}
        </ElTag>
      </span>
    </template>
    <template #actions>
      <ElSelect v-if="versions.length > 1" :model-value="selectedKey" class="version-picker" filterable
        aria-label="切换表面效果与版本" placeholder="切换版本" :disabled="busy" @change="selectVersion">
        <template #label>切换版本</template>
        <ElOption v-for="item in versions" :key="productVersionKey(item)" :value="productVersionKey(item)"
          :label="[formatFactoryCode(item), item.finishing_name, productVersionStatusLabels[item.state]].join(' · ')" />
      </ElSelect>
      <slot name="actions" />
      <ElButton v-permission="PRODUCT_PERMISSIONS.finishing" :disabled="busy" @click="open('finishing')">新建表面效果</ElButton>
      <ElButton v-permission="PRODUCT_PERMISSIONS.version" :disabled="busy" @click="open('version')">新建版本</ElButton>
      <ElButton v-if="selected.state === 'draft'" v-permission="PRODUCT_PERMISSIONS.versionPublish"
        type="primary" :disabled="busy" @click="publish">发布版本</ElButton>
    </template>
    <slot>
      <dl class="identity">
        <div><dt>厂编</dt><dd>{{ selected.product_code }}</dd></div>
        <div><dt>表面效果编号</dt><dd>{{ selected.finishing_code }}</dd></div>
        <div><dt>表面效果</dt><dd>{{ selected.finishing_name }}</dd></div>
        <div><dt>版本</dt><dd>{{ selected.version }}</dd></div>
      </dl>
    </slot>
  </DataTableCard>
  <ComplexFormDialog :model-value="!!creating" :title="creating === 'finishing' ? '新建表面效果' : '新建版本'" @closed="creating = undefined" size="complex" :busy="busy">
    <DialogSection title="工程产品">
      <p>来源：{{ formatFactoryCode(selected) }} · {{ selected.finishing_name }}{{ creating === 'finishing' ? '（复制 BOM 和流程图）' : '' }}</p>
      <ElForm label-position="top" :disabled="busy" @submit.prevent="submit">
        <DialogFieldGrid>
          <ElFormItem v-if="creating === 'finishing'" label="表面效果编号" required>
            <ElInput v-model.trim="draft.finishing_code" maxlength="100" placeholder="如 B" />
          </ElFormItem>
          <ElFormItem v-if="creating === 'finishing'" label="表面效果" required>
            <ElInput v-model.trim="draft.finishing_name" maxlength="100" placeholder="如 哑光黑" />
          </ElFormItem>
          <ElFormItem label="新版本" required>
            <ElInput v-model="draft.version" maxlength="100" placeholder="至少两位数字，如 02" />
          </ElFormItem>
          <ElCheckbox v-if="creating === 'version'" v-model="draft.copy">复制当前流程图</ElCheckbox>
        </DialogFieldGrid>
      </ElForm>
    </DialogSection>
    <template #footer>
      <ElButton type="primary" :disabled="!valid" :loading="busy" @click="submit">创建草稿</ElButton>
    </template>
  </ComplexFormDialog>
</template>

<style scoped>
.version-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; overflow-wrap: anywhere; }
.version-picker { width: 136px; }
.identity { display: grid; grid-template-columns: 1fr 1fr 1.5fr 1fr; gap: 16px 24px; margin: 0; }
.identity dt { color: var(--erp-text-muted); font-size: 13px; }
.identity dd { margin: 4px 0 0; color: var(--erp-text); font-size: 16px; font-weight: 600; overflow-wrap: anywhere; }
@media (max-width: 760px) {
  .identity { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
