<script setup lang="ts">
import { FormDialog } from '@/shared/dialog'
import { showActionError, warnInput } from '@/shared/feedback/actionMessage'
import { onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'
import { queryCustomers, type Customer } from '@/features/customers'
import { queryCustomerCodes } from '@/features/process-designer'
import { createOrder, updateDraft, type CustomerOrder, type OrderInput } from './api'

const props = defineProps<{ draft?: CustomerOrder }>()
const visible = defineModel<boolean>({ required: true })
const emit = defineEmits<{ saved: [] }>()
const customers = ref<Customer[]>([])
type ProductChoice = Awaited<ReturnType<typeof queryCustomerCodes>>[number]
const choices = ref<ProductChoice[]>([])
const selected = ref<ProductChoice>()
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const searchError = ref('')
const form = reactive({ customer_code: '', no: '', order_date: '', delivery_date: '', note: '' })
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
    const result = await queryCustomers()
    if (current === revision) customers.value = result
  } catch (cause) {
    if (current === revision) error.value = getApiErrorDetail(cause)?.message || '客户加载失败'
  }
}

async function save() {
  if (saving.value) return
  if (!form.customer_code || !form.no.trim() || !form.order_date || !form.delivery_date || form.delivery_date < form.order_date) {
    error.value = warnInput('请核对客户、客户单号、下单日和交货日')
    return
  }
  const items = lines.value.map(({ customer_product_code, quantity, note }) => ({
    customer_product_code: customer_product_code.trim(), quantity, note: note.trim(),
  }))
  if (!items.length || items.length > 1000 || items.some(item => !item.customer_product_code || !Number.isSafeInteger(item.quantity) || item.quantity < 1)) {
    error.value = warnInput('请填写客编和有效数量，最多 1000 条')
    return
  }
  saving.value = true
  error.value = ''
  try {
    if (props.draft) await updateDraft({ ...form, items }, props.draft.revision)
    else await createOrder({ ...form, items })
    if (visible.value) {
      ElMessage.success('订单草稿已保存')
      visible.value = false
      emit('saved')
    }
  } catch (cause) { if (visible.value) error.value = showActionError(cause, '订单保存失败') }
  finally { saving.value = false }
}

watch(visible, open => {
  revision++
  productRequest?.abort()
  if (!open) return
  Object.assign(form, { customer_code: '', no: '', order_date: '', delivery_date: '', note: '' })
  const draft = props.draft
  if (draft) {
    const { customer_code, no, order_date, delivery_date, note } = draft
    Object.assign(form, { customer_code, no, order_date, delivery_date, note })
  }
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
  <FormDialog v-model="visible" :title="draft ? '编辑草稿' : '新建订单'" size="lg" :busy="saving">
    <ElForm :disabled="saving" label-position="top" @submit.prevent="save">
      <div class="order-grid">
        <ElFormItem label="客户" required>
          <ElSelect v-model="form.customer_code" filterable placeholder="选择客户" @change="changeCustomer">
            <ElOption v-for="customer in customers" :key="customer.code" :label="customer.name" :value="customer.code" />
          </ElSelect>
        </ElFormItem>
        <ElFormItem label="客户单号" required><ElInput v-model="form.no" :disabled="!!draft" maxlength="200" /></ElFormItem>
        <ElFormItem label="下单日期" required><ElDatePicker v-model="form.order_date" type="date" value-format="YYYY-MM-DD" /></ElFormItem>
        <ElFormItem label="交货日期" required><ElDatePicker v-model="form.delivery_date" type="date" value-format="YYYY-MM-DD" /></ElFormItem>
      </div>
      <div class="line-tools">
        <ElSelect v-model="selected" filterable remote :remote-method="searchProducts" :loading="loading"
          :disabled="!form.customer_code || lines.length >= 1000" placeholder="选择客编或手动填写" value-key="customer_product_code"
          @change="addLine">
          <ElOption v-for="product in choices" :key="product.customer_product_code" :value="product"
            :label="`${product.customer_product_code} · ${product.product_name}`" />
        </ElSelect>
        <ElButton :disabled="lines.length >= 1000" @click="addLine()">自定义明细</ElButton>
      </div>
      <ElAlert v-if="searchError" :title="searchError" type="error" :closable="false" />
      <section v-for="line in lines" :key="line.key" class="order-line">
        <div class="order-grid">
          <ElFormItem label="客编" required><ElInput v-model="line.customer_product_code" maxlength="200" /></ElFormItem>
          <ElFormItem label="订单数" required><ElInputNumber v-model="line.quantity" :min="1" :max="Number.MAX_SAFE_INTEGER" :precision="0" /></ElFormItem>
          <ElFormItem label="明细备注"><ElInput v-model="line.note" maxlength="1000" /></ElFormItem>
        </div>
        <ElButton link type="danger" @click="lines = lines.filter(item => item.key !== line.key)">移除明细</ElButton>
      </section>
      <ElFormItem label="备注"><ElInput v-model="form.note" type="textarea" :rows="2" maxlength="1000" /></ElFormItem>
      <ElAlert v-if="error" :title="error" type="error" :closable="false" />
    </ElForm>
    <template #footer><ElButton type="primary" :loading="saving" @click="save">保存草稿</ElButton></template>
  </FormDialog>
</template>

<style scoped>
.order-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0 16px; }
.order-grid :deep(.el-select), .order-grid :deep(.el-date-editor) { width: 100%; }
.line-tools { display: flex; gap: 12px; margin-bottom: 12px; }
.line-tools .el-select { flex: 1; min-width: 0; }
.order-line { padding: 14px; margin-bottom: 12px; border: 1px solid var(--erp-border); border-radius: 8px; }
</style>
