<script setup lang="ts">
import { ref, watch } from 'vue'
import { queryWorkshopRecords } from '@/features/workshop-catalog'
import { errorText } from './workshop'

const props = defineProps<{ kind: 'workers' | 'processes'; node?: string; workshop?: string; pieceOnly?: boolean; selectOnlyProcess?: boolean; defaultWorker?: string | null }>()
const selected = defineModel<string>({ required: true })
const emit = defineEmits<{ workshop: [code?: string, group?: string] }>()
const options = ref<Awaited<ReturnType<typeof queryWorkshopRecords>>['data']>([])
const loading = ref(false)
const error = ref('')
let request = 0
function changeSelection(code?: string) {
  selected.value = code ?? ''
  const option = options.value.find(item => item.code === code)
  emit('workshop', option?.workshop_code ?? undefined, option?.group_code ?? undefined)
}

async function search(keyword = '', initial = false) {
  const token = ++request
  loading.value = true
  error.value = ''
  try {
    const result = await queryWorkshopRecords(props.kind, 1, keyword, true, props.workshop, props.node)
    if (token !== request) return
    options.value = result.data.filter(item => !props.pieceOnly || item.pay_type === 'piece')
    const preferred = initial && props.kind === 'workers' ? props.defaultWorker : null
    if (preferred && !options.value.some(item => item.code === preferred) && result.total > result.data.length) {
      const match = await queryWorkshopRecords('workers', 1, '', true, props.workshop, props.node, preferred)
      if (token !== request) return
      const worker = match.data.find(item => item.code === preferred && (!props.pieceOnly || item.pay_type === 'piece'))
      if (worker) options.value.unshift(worker)
    }
    if (preferred && !selected.value && options.value.some(item => item.code === preferred && item.enabled)) {
      changeSelection(preferred)
    }
    if (initial && props.selectOnlyProcess && props.kind === 'processes' && result.total === 1 && options.value[0]) {
      changeSelection(options.value[0].code)
    }
  } catch (cause) {
    if (token === request) error.value = errorText(cause)
  } finally {
    if (token === request) loading.value = false
  }
}
watch(() => [props.workshop, props.node], () => {
  selected.value = ''
  options.value = []
  void search('', true)
}, { immediate: true })
</script>
<template>
  <ElSelect :model-value="selected" filterable remote clearable :loading="loading" :remote-method="search"
    :placeholder="kind === 'processes' ? '搜索工艺名称' : node === 'OP-OUTSOURCE' ? '搜索加工商' : '搜索工人姓名'" @update:model-value="changeSelection">
    <ElOption v-for="item in options" :key="item.code" :value="item.code"
      :label="[item.name, kind === 'processes' ? item.code : '', item.workshop_name, item.pay_type === 'time' ? '计时' : item.pay_type === 'piece' ? '计件' : ''].filter(Boolean).join(' · ')" />
  </ElSelect>
  <ElText v-if="error" type="danger">{{ error }}</ElText>
</template>
