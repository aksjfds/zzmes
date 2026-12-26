<script setup lang="ts">
import { quantityIssue, totalIssue } from '@/shared/feedback/quantityMessage'
import { computed, onMounted, ref } from 'vue'
import { useCommand } from '@/shared/api/command'
import { getApiErrorDetail, service } from '@/shared/api/request'
import { ComplexFormDialog, DialogFieldGrid, DialogQuantity, DialogSection, useDialogRequest } from '@/shared/dialog'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { warnInput } from '@/shared/feedback/actionMessage'

type Purchase = { no: string; quantity: number; remaining: number }
type Task = {
  frozen: boolean
  id: number; plan_no: string; product_code: string; finishing_code: string; version: string
  item_code: string; item_name: string; task_quantity: number; purchases: Purchase[]
}
type Options = { data: Task[]; bins: { code: string; name: string }[]; next_after_id: number | null }

const props = defineProps<{ initialBin: string }>()
defineEmits<{ close: []; saved: [] }>()
const start = useDialogRequest()
const submit = useCommand()
const loading = ref(false)
const error = ref('')
const tasks = ref<Task[]>([])
const bins = ref<Options['bins']>([])
const taskId = ref<number>()
const warehouse = ref('')
const purchaseNo = ref<string | undefined>('new')
const quantity = ref<number>()
const received = ref<number>()
const accepted = ref<number>()
const returned = ref(0)
const note = ref('')
const task = ref<Task>()
const purchase = computed(() => task.value?.purchases.find(row => row.no === purchaseNo.value))
const remaining = computed(() => purchase.value?.remaining ?? quantity.value)

const keyword = ref('')
const after = ref<number | null>(null)
async function load(more = false) {
  const signal = start()
  loading.value = true
  error.value = ''
  try {
    const { data } = await service.get<Options>('/warehouse-stock/purchase-options', {
      signal, dialogLookup: true, params: { after_id: more ? after.value : 0, limit: 50, keyword: keyword.value },
    })
    if (signal.aborted) return
    tasks.value = more ? tasks.value.concat(data.data) : data.data
    bins.value = data.bins
    after.value = data.next_after_id
    if (!warehouse.value && bins.value.some(bin => bin.code === props.initialBin)) warehouse.value = props.initialBin
  } catch (cause) {
    if (!signal.aborted) error.value = getApiErrorDetail(cause)?.message || '外购任务读取失败'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
function search(text: string) {
  const term = text.trim()
  if (keyword.value === term) return
  keyword.value = term
  after.value = null
  tasks.value = []
  void load()
}
onMounted(() => load())

function resetCounts() {
  quantity.value = purchase.value?.quantity
  received.value = accepted.value = undefined
  returned.value = 0
  note.value = ''
}

function changeTask() {
  task.value = tasks.value.find(row => row.id === taskId.value)
  const purchases = task.value?.purchases ?? []
  purchaseNo.value = purchases.length > 1 ? undefined : purchases[0]?.no ?? 'new'
  resetCounts()
}

function save() {
  if (!task.value) {
    warnInput('请选择工序任务')
    return false
  }
  const issue = !warehouse.value ? '请选择仓位'
    : !purchaseNo.value ? '请选择采购记录或新增采购'
    : quantityIssue('采购数量', quantity.value)
      || quantityIssue('接收数量', received.value)
      || quantityIssue('实收数量', accepted.value, 0)
      || quantityIssue('退货数量', returned.value, 0)
  if (issue || received.value == null || accepted.value == null) {
    warnInput(issue)
    return false
  }
  if (received.value > (remaining.value ?? 0)) {
    warnInput(`本次最多可接收 ${remaining.value} 件`)
    return false
  }
  const difference = totalIssue('接收', received.value, accepted.value + returned.value)
  if (difference) {
    warnInput(difference + '，请核对实收和退货数量')
    return false
  }
  if (returned.value && !note.value.trim()) {
    warnInput('请在备注中填写退货原因')
    return false
  }
  return submit('post', '/warehouse-stock/purchases', {
    task_id: task.value.id, warehouse_code: warehouse.value, purchase_no: purchase.value?.no ?? null,
    quantity: quantity.value, received: received.value, accepted: accepted.value,
    returned: returned.value, note: note.value.trim() || null,
  })
}
</script>

<template>
  <ComplexFormDialog title="外购入库" :submit="save" submit-text="确认入库" success-message="已登记外购入库"
    :disabled="loading || !!error || !task || !warehouse || !purchaseNo" @closed="$emit('close')" @success="$emit('saved')">
    <LoadErrorAlert :message="error" :loading="loading" @retry="load(after != null)" />
    <ElForm label-position="top" @submit.prevent>
      <DialogSection title="外购任务">
        <DialogFieldGrid>
          <ElFormItem label="工序任务" required>
            <ElSelect v-model="taskId" filterable remote :remote-method="search" placeholder="选择外购入库任务" no-data-text="暂无外购入库任务"
              :loading="loading" @change="changeTask">
              <ElOption v-for="row in tasks" :key="row.id" :value="row.id" :disabled="row.frozen"
                :label="row.plan_no + ' · ' + row.item_code + ' ' + row.item_name">
                {{ row.plan_no }} · {{ row.item_code }} {{ row.item_name }} <ElTag v-if="row.frozen" type="primary" size="small">已冻结</ElTag>
              </ElOption>
              <template v-if="after != null" #footer>
                <ElButton link type="primary" :loading="loading" @click="load(true)">加载更多</ElButton>
              </template>
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="仓位" required>
            <ElSelect v-model="warehouse" placeholder="选择仓位">
              <ElOption v-for="bin in bins" :key="bin.code" :value="bin.code" :label="bin.name" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem v-if="task?.purchases.length" label="采购记录" required>
            <ElSelect v-model="purchaseNo" placeholder="选择采购记录" @change="resetCounts">
              <ElOption v-for="row in task.purchases" :key="row.no" :value="row.no"
                :label="row.no + ' · 待收 ' + row.remaining + ' 件'" />
              <ElOption value="new" label="新增采购" />
            </ElSelect>
          </ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
      <DialogSection title="收货数量">
        <template v-if="task" #actions><span class="erp-muted">计划 {{ task.task_quantity }} 件</span></template>
        <DialogFieldGrid>
          <ElFormItem label="采购数量" required><DialogQuantity label="采购数量" v-model="quantity" :disabled="!!purchase" /></ElFormItem>
          <ElFormItem label="接收数量" required><DialogQuantity label="接收数量" v-model="received" /></ElFormItem>
          <ElFormItem label="实收数量（质检合格）" required><DialogQuantity label="实收数量" v-model="accepted" :min="0" /></ElFormItem>
          <ElFormItem label="退货数量" required><DialogQuantity label="退货数量" v-model="returned" :min="0" /></ElFormItem>
          <ElFormItem label="备注" :required="!!returned">
            <ElInput v-model="note" type="textarea" :rows="2" maxlength="1000" :placeholder="returned ? '填写退货原因' : '选填'" />
          </ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
    </ElForm>
  </ComplexFormDialog>
</template>
