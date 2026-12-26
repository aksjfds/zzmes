<script setup lang="ts">
import { quantityIssue } from '@/shared/feedback/quantityMessage'
import { DialogSection, DialogDetailList, DialogFieldGrid, DialogQuantity, ComplexFormDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/shared/api/request'
import { queryCustomers, type Customer } from '@/features/customers'
import { queryCustomerCodes } from '@/features/engineering'
import { useCommand } from '@/shared/api/command'
import { updateDraft, type CustomerOrder, type OrderInput } from './api'

const props = defineProps<{ draft?: CustomerOrder }>()
const visible = defineModel<boolean>({ required: true })
const emit = defineEmits<{ saved: [created: boolean] }>()
const submitOrder = useCommand()
const customers = ref<Customer[]>([])
type ProductChoice = Awaited<ReturnType<typeof queryCustomerCodes>>[number]
const choices = ref<ProductChoice[]>([])
const selected = ref<ProductChoice>()
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const invalidKey = ref<number>()
const detailList = ref<{ lineLabel: (key: number) => string }>()
const searchError = ref('')
const form = reactive({ customer_code: '', no: '', upstream_no: '', order_date: '', delivery_date: '', note: '' })
const lines = ref<(OrderInput['items'][number] & { key: number })[]>([])
let revision = 0
let key = 0
let productRequest: AbortController | undefined

async function searchProducts(keyword = '') {
  if (!form.customer_code) return
  productRequest?.abort()
  const request = new AbortController()
  productRequest = request
  loading.value = true
  searchError.value = ''
  try {
    const result = await queryCustomerCodes(form.customer_code, keyword, request.signal)
    if (!request.signal.aborted) choices.value = [...new Map(result.map(item => [item.customer_product_code, item])).values()]
  } catch (cause) {
    if (!request.signal.aborted) searchError.value = getApiErrorDetail(cause)?.message || '产品加载失败'
  } finally { if (productRequest === request) loading.value = false }
}

function addLine(product?: ProductChoice) {
  invalidKey.value = undefined
  error.value = ''
  if (product && lines.value.length === 1 && !lines.value[0]?.customer_product_code && !lines.value[0]?.note && lines.value[0]?.quantity === 1) lines.value = []
  lines.value.push({ key: ++key, customer_product_code: product?.customer_product_code ?? '', quantity: 1, note: '' })
  selected.value = undefined
}

function changeCustomer() {
  productRequest?.abort()
  productRequest = undefined
  choices.value = []
  selected.value = undefined
  searchError.value = ''
  loading.value = false
  if (form.customer_code) void searchProducts()
}

async function loadCustomers() {
  const current = revision
  try {
    const result = await queryCustomers(undefined, true)
    if (current === revision) customers.value = result
  } catch (cause) {
    if (current === revision) error.value = getApiErrorDetail(cause)?.message || '客户加载失败'
  }
}

async function save() {
  if (saving.value) return
  invalidKey.value = undefined
  const issue = !form.customer_code ? '请选择客户'
    : !form.no.trim() ? '请填写客户单号'
    : !form.order_date ? '请选择下单日期'
    : !form.delivery_date ? '请选择交货日期'
    : form.delivery_date < form.order_date ? '交货日期不能早于下单日期'
    : !lines.value.length ? '请添加订单明细'
    : lines.value.length > 1000 ? '每张订单最多填写 1000 条明细' : ''
  if (issue) {
    error.value = warnInput(issue)
    return
  }
  for (const line of lines.value) {
    const problem = !line.customer_product_code.trim() ? '请填写客编' : quantityIssue('订单数', line.quantity)
    if (problem) {
      invalidKey.value = line.key
      error.value = warnInput((detailList.value?.lineLabel(line.key) ?? '') + problem)
      return
    }
  }
  const items = lines.value.map(({ customer_product_code, quantity, note }) => ({
    customer_product_code: customer_product_code.trim(), quantity, note: note.trim(),
  }))
  saving.value = true
  error.value = ''
  try {
    const created = !props.draft
    if (props.draft) await updateDraft({ ...form, items }, props.draft.revision)
    else await submitOrder('post', '/customer-orders', { ...form, items })
    if (visible.value) {
      ElMessage.success('订单草稿已保存')
      visible.value = false
    }
    emit('saved', created)
  } catch (cause) { if (visible.value) error.value = showActionError(cause, '订单保存失败') }
  finally { saving.value = false }
}

watch(visible, open => {
  revision++
  productRequest?.abort()
  if (!open) return
  const draft = props.draft
  Object.assign(form, {
    customer_code: draft?.customer_code ?? '', no: draft?.no ?? '', upstream_no: draft?.upstream_no ?? '',
    order_date: draft?.order_date ?? '', delivery_date: draft?.delivery_date ?? '', note: draft?.note ?? '',
  })
  lines.value = draft?.items.map(({ customer_product_code, quantity, note }) =>
    ({ key: ++key, customer_product_code, quantity, note })) ?? []
  if (!lines.value.length) addLine()
  error.value = ''
  changeCustomer()
  void loadCustomers()
}, { immediate: true })
onBeforeUnmount(() => { revision++; productRequest?.abort() })
</script>

<template>
  <ComplexFormDialog v-model="visible" :title="draft ? '编辑草稿' : '新建订单'" size="complex" :busy="saving">
    <ElForm @change="invalidKey = undefined; error = ''" :disabled="saving" label-position="top" @submit.prevent="save">
      <DialogSection title="订单资料">
        <DialogFieldGrid>
          <ElFormItem label="客户" required>
            <ElSelect v-model="form.customer_code" filterable placeholder="选择客户" @change="changeCustomer">
              <ElOption v-for="customer in customers" :key="customer.code" :label="customer.name" :value="customer.code" />
            </ElSelect>
          </ElFormItem>
          <ElFormItem label="客户单号" required><ElInput v-model="form.no" :disabled="!!draft" maxlength="200" /></ElFormItem>
          <ElFormItem label="下单日期" required><ElDatePicker v-model="form.order_date" type="date" value-format="YYYY-MM-DD" /></ElFormItem>
          <ElFormItem label="交货日期" required><ElDatePicker v-model="form.delivery_date" type="date" value-format="YYYY-MM-DD" /></ElFormItem>
          <ElFormItem label="上游单号"><ElInput v-model.trim="form.upstream_no" maxlength="200" placeholder="选填" /></ElFormItem>
          <ElFormItem label="备注"><ElInput v-model="form.note" type="textarea" :rows="2" maxlength="1000" /></ElFormItem>
        </DialogFieldGrid>
      </DialogSection>
      <DialogSection title="订单明细">
        <template #actions>
          <ElButton link type="primary" :disabled="lines.length >= 1000" @click="addLine()">自定义明细</ElButton>
        </template>
        <div class="line-tools">
          <ElSelect v-model="selected" filterable remote :remote-method="searchProducts" :loading="loading"
            :disabled="!form.customer_code || lines.length >= 1000" placeholder="选择客编或手动填写" value-key="customer_product_code"
            @change="addLine">
            <ElOption v-for="product in choices" :key="product.customer_product_code" :value="product"
              :label="`${product.customer_product_code} · ${product.product_name} · ${product.finishing_name}`" />
          </ElSelect>
        </div>
        <ElAlert v-if="searchError" :title="searchError" type="error" :closable="false" />
        <DialogDetailList ref="detailList" :lines="lines" :invalid-key="invalidKey" removable @remove="lines.splice($event, 1); invalidKey = undefined; error = ''" v-slot="{ line }">
          <DialogFieldGrid>
            <ElFormItem label="客编" required><ElInput v-model="line.customer_product_code" maxlength="200" /></ElFormItem>
            <ElFormItem label="订单数" required><DialogQuantity label="订单数" v-model="line.quantity" :max="Number.MAX_SAFE_INTEGER" /></ElFormItem>
            <ElFormItem label="明细备注"><ElInput v-model="line.note" maxlength="1000" /></ElFormItem>
          </DialogFieldGrid>
        </DialogDetailList>
      </DialogSection>
      <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    </ElForm>
    <template #footer><ElButton type="primary" :loading="saving" @click="save">保存草稿</ElButton></template>
  </ComplexFormDialog>
</template>

<style scoped>
.line-tools { display: flex; gap: 12px; margin-bottom: 12px; }
.line-tools .el-select { flex: 1; min-width: 0; }
</style>
