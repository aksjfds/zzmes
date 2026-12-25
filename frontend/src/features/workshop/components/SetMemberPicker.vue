<script setup lang="ts">
import { useSearchTerm } from '@/shared/table/useSearchTerm'
import SearchFilters from '@/shared/layout/SearchFilters.vue'
import { SelectDialog } from '@/shared/dialog'
import { onBeforeUnmount, ref, watch } from 'vue'
import { getApiErrorDetail } from '@/shared/api/request'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { querySetProcesses, type SetProcess, type SetScope } from '../processSets'

const props = defineProps<{ scope: SetScope }>()
const emit = defineEmits<{ choose: [process: SetProcess]; close: [] }>()
const keyword = ref('')
const term = useSearchTerm(keyword)
const rows = ref<SetProcess[]>([])
const next = ref<string | null>(null)
const loading = ref(false)
const error = ref('')
let request = 0

async function load(after?: string) {
  const token = ++request
  loading.value = true
  error.value = ''
  if (!after) {
    next.value = null
    rows.value = []
  }
  try {
    const page = await querySetProcesses(props.scope, term.value, after)
    if (token !== request) return
    rows.value = after ? [...rows.value, ...page.data] : page.data
    next.value = page.next_code
  } catch (cause) {
    if (token === request) error.value = getApiErrorDetail(cause)?.message || '工艺读取失败'
  } finally {
    if (token === request) loading.value = false
  }
}
watch(term, () => load(), { immediate: true })
onBeforeUnmount(() => { request++ })
function choose(selection: SetProcess[]) {
  if (selection[0]) emit('choose', selection[0])
}
</script>

<template>
  <SelectDialog size="complex" :title="'选择工艺 · ' + scope.label" :rows="rows" row-key="code"
    :loading="loading" :disabled="!!error" empty-text="暂无匹配的已启用工艺"
    @confirm="choose" @closed="emit('close')">
    <template #search>
      <SearchFilters v-model:search="keyword" :maxlength="100" placeholder="名称、编号或车间" />
      <LoadErrorAlert :message="error" :loading="loading" @retry="load(next ?? undefined)" />
    </template>
    <ElTableColumn prop="name" label="工艺" min-width="130" />
    <ElTableColumn prop="workshop_name" label="归属" min-width="95" />
    <ElTableColumn prop="code" label="工艺编号" min-width="135" />
    <template #pagination>
      <ElButton v-if="next" link type="primary" :loading="loading" @click="load(next)">加载更多</ElButton>
    </template>
  </SelectDialog>
</template>
