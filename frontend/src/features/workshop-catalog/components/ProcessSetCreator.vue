<script setup lang="ts">
import { DialogFieldGrid, DialogSection, DialogTable } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { useMotion } from '@/shared/motion/useMotion'
import { computed, nextTick, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'
import { useAuthStore } from '@/stores/auth'
import { queryTaskProducts } from '@/features/production-departments'
import { DEPARTMENT_WORK_ORDER_VIEW } from '@/permission/constants'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { inspectionChoices, inspectionLabel, saveSetVersion, memberError, type ProcessSetOption, type SetProcess, type SetScope, type SetMember } from '../processSets'
import SetMemberPicker from './SetMemberPicker.vue'

const props = defineProps<{ departmentCode: string; scopes: SetScope[]; taskProduct?: string; mainQcCode?: string | null; initialAssembly?: ProcessSetOption }>()
const emit = defineEmits<{ created: [option: ProcessSetOption]; saving: [value: boolean] }>()
const auth = useAuthStore()
const { play, reducedMotion } = useMotion()
const scope = ref<SetScope>(props.scopes[0]!)
const product = ref(props.taskProduct ?? '')
const productError = ref('')
const version = ref('')
const members = ref<SetMember[]>([])
// 主流程质检只约束末尾。增删或移动工艺时，其余检验设置随工艺保留。
const catalogMainQC = ref(false)
const endsAtMainQC = computed(() => props.taskProduct ? !!props.mainQcCode : catalogMainQC.value)
function setInspection(row: SetMember, index: number, value: string) {
  if (!props.taskProduct && index === members.value.length - 1) catalogMainQC.value = value === 'main'
  if (value !== 'main') row.inspection = value
}
const picker = ref<{ index?: number }>()
const saving = ref(false)
const attempted = ref(false)
const error = ref('')
let memberKey = 0
let lookup = 0
const initial = props.initialAssembly?.members[0]
if (initial) {
  members.value.push({
    key: ++memberKey, price: String(initial.unit_price), inspection: initial.inspection_after ?? 'self',
    process: { code: initial.process_code, name: initial.process_name, workshop_code: null,
      workshop_name: scope.value.label, group_code: scope.value.code },
  })
}

const issues = computed(() => members.value.map(member => memberError(member, scope.value, attempted.value)))
const firstError = computed(() => {
  if (!product.value.trim()) return '请填写厂编'
  if (!version.value) return '请填写路线版本'
  if (!members.value.length) return '请至少添加一道工艺'
  const index = issues.value.findIndex(Boolean)
  return index < 0 ? '' : '第 ' + (index + 1) + ' 道工艺，' + issues.value[index]
})
const scopeKey = (item: SetScope) => item.kind + ':' + item.code
const scopeValue = computed({
  get: () => scopeKey(scope.value),
  set: (key: string) => {
    const selected = props.scopes.find(item => scopeKey(item) === key)
    if (selected) scope.value = selected
  },
})


async function suggestProducts(term: string, done: (data: { value: string; name: string }[]) => void) {
  const token = ++lookup
  productError.value = ''
  try {
    const result = await queryTaskProducts(props.departmentCode, term.trim())
    if (token === lookup) done(result)
  } catch (cause) {
    if (token !== lookup) return
    productError.value = getApiErrorDetail(cause)?.message || '厂编读取失败，可手填'
    done([])
  }
}

function choose(process: SetProcess) {
  const target = picker.value
  if (!target) return
  if (members.value.some((item, index) => item.process.code === process.code && index !== target.index)) {
    ElMessage.warning('该工艺已在路线中，请选择其他工艺')
    return
  }
  if (target.index === undefined) {
    members.value.push({ key: ++memberKey, process, price: '', inspection: 'self' })
  } else {
    const row = members.value[target.index]
    if (row && row.process.code !== process.code) {
      row.process = process
      row.price = ''
    }
  }
  picker.value = undefined
}

async function moveStep(event: MouseEvent, index: number, direction: -1 | 1) {
  const target = index + direction
  if (saving.value || target < 0 || target >= members.value.length) return
  const row = event.currentTarget instanceof Element ? event.currentTarget.closest('tr') : null
  const neighbor = direction < 0 ? row?.previousElementSibling : row?.nextElementSibling
  const rows = !reducedMotion.value && row && neighbor instanceof HTMLTableRowElement ? [row, neighbor] : []
  const tops = rows.map(item => item.getBoundingClientRect().top)

  const [step] = members.value.splice(index, 1)
  if (!step) return
  members.value.splice(target, 0, step)
  if (!rows.length) return

  await nextTick()
  // 连续换位从当前画面接续，只中断这两行上一次的位移动画。
  for (const item of rows) {
    item.getAnimations().find(animation => animation.id === 'process-step')?.cancel()
  }
  const offsets = rows.map((item, i) => tops[i]! - item.getBoundingClientRect().top)
  rows.forEach((item, i) => {
    play(item, [
      { translate: `0 ${offsets[i]}px`, zIndex: item === row ? 2 : 1 },
      { translate: '0 0', zIndex: item === row ? 2 : 1 },
    ], { id: 'process-step' })
  })
}

function reset() {
  if (saving.value) return
  scope.value = props.scopes[0]!
  lookup++
  product.value = props.taskProduct ?? ''
  version.value = ''
  error.value = ''
  productError.value = ''
  members.value = []
  catalogMainQC.value = false
  attempted.value = false
}

async function create() {
  if (saving.value) return false
  attempted.value = true
  error.value = ''
  if (firstError.value) {
    warnInput(firstError.value)
    return false
  }
  saving.value = true
  emit('saving', true)
  try {
    const data = await saveSetVersion(props.departmentCode, product.value.trim(), scope.value, version.value, members.value, endsAtMainQC.value)
    ElMessage.success('已创建工艺路线版本 ' + data.set_version)
    emit('created', data)
    version.value = ''
    attempted.value = false
  } catch (cause) {
    error.value = showActionError(cause, '创建路线失败')
    return false
  } finally {
    saving.value = false
    emit('saving', false)
  }
}
const dirty = computed(() => !!version.value || members.value.length > 0
  || product.value !== (props.taskProduct ?? '') || scopeValue.value !== scopeKey(props.scopes[0]!))
defineExpose({ dirty, create, reset })
</script>

<template>
  <DataTableCard embedded>
    <ElForm label-position="top" :disabled="saving" @input="error = ''" @change="error = ''" @submit.prevent>
      <DialogSection title="路线资料">
        <DialogFieldGrid>
          <ElFormItem v-if="!taskProduct" label="产品厂编" required :error="attempted && !product.trim() ? '请填写厂编' : ''">
            <ElAutocomplete v-if="auth.hasPermission(DEPARTMENT_WORK_ORDER_VIEW)" v-model="product"
              :fetch-suggestions="suggestProducts" placeholder="搜索厂编或品名，也可手填厂编" maxlength="200" clearable>
              <template #default="{ item }">{{ item.value }} · {{ item.name }}</template>
            </ElAutocomplete>
            <ElInput v-else v-model="product" maxlength="200" placeholder="输入厂编" clearable />
          </ElFormItem>
          <ElFormItem v-if="!taskProduct" label="适用范围" required>
            <ElSelect v-model="scopeValue" filterable>
              <ElOption v-for="item in scopes" :key="scopeKey(item)" :value="scopeKey(item)" :label="item.label" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="路线版本" required :error="attempted && !version ? '请填写新版本' : ''">
            <ElInput v-model.trim="version" maxlength="100" placeholder="如 V1" clearable />
          </ElFormItem>
        </DialogFieldGrid>
        <ElText v-if="productError" type="warning">{{ productError }}</ElText>
      </DialogSection>
      <DialogSection :title="'加工工艺（' + members.length + '）'">
        <template #actions>
          <ElButton type="primary" link :disabled="members.length >= 500" @click="picker = {}">添加工艺</ElButton>
        </template>
        <DialogTable :rows="members" row-key="key" :max-height="taskProduct ? '34vh' : undefined" empty-text="请按加工顺序添加工艺">
          <ElTableColumn type="index" label="步骤" width="62" />
          <ElTableColumn label="工艺" min-width="130">
            <template #default="{ row, $index }">
              {{ row.process.name }}
              <div v-if="issues[$index]">
                <ElText type="danger">{{ issues[$index] }}</ElText>
              </div>
            </template>
          </ElTableColumn>
          <ElTableColumn prop="process.workshop_name" label="归属" min-width="98" />
          <ElTableColumn label="加工单价" min-width="138">
            <template #default="{ row }">
              <ElInput v-model.trim="row.price" inputmode="decimal" placeholder="最多 2 位小数" />
            </template>
          </ElTableColumn>
          <ElTableColumn label="工艺后检验" min-width="150">
            <template #default="{ row, $index }">
              <span v-if="taskProduct && mainQcCode && $index === members.length - 1">
                {{ inspectionLabel(null, mainQcCode) }}
              </span>
              <ElSelect v-else :aria-label="row.process.name + '后检验'"
                :model-value="catalogMainQC && $index === members.length - 1 ? 'main' : row.inspection"
                @update:model-value="setInspection(row, $index, $event)">
                <ElOption v-for="option in inspectionChoices" :key="option.value" v-bind="option" />
                <ElOption v-if="!taskProduct && $index === members.length - 1" value="main" label="主流程质检" />
              </ElSelect>
            </template>
          </ElTableColumn>
          <ElTableColumn label="操作" width="202" fixed="right" class-name="table-actions" :show-overflow-tooltip="false">
            <template #default="{ $index }">
              <ElButton link type="primary" :disabled="$index === 0" @click="moveStep($event, $index, -1)">上移</ElButton>
              <ElButton link type="primary" :disabled="$index === members.length - 1" @click="moveStep($event, $index, 1)">下移</ElButton>
              <ElButton link type="primary" @click="picker = { index: $index }">更换</ElButton>
              <ElButton link type="danger" @click="members.splice($index, 1)">移除</ElButton>
            </template>
          </ElTableColumn>
        </DialogTable>
      </DialogSection>
    </ElForm>
    <ElAlert v-if="error || (attempted && firstError)" type="error" :title="error || firstError" :closable="false" />
  </DataTableCard>
  <SetMemberPicker v-if="picker" :scope="scope" @choose="choose" @close="picker = undefined" />
</template>

<style scoped>
.el-alert { margin: 12px 0; }
</style>
