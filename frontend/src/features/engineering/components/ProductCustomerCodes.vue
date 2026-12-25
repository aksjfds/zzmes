<script setup lang="ts">
import { PRODUCT_PERMISSIONS } from '@/app/permission/constants'
import { DialogSection, ComplexFormDialog } from '@/shared/dialog'
import { showActionError } from '@/shared/feedback/actionMessage'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { getApiErrorDetail } from '@/shared/api/request'
import { queryCustomers, createCustomer, type Customer } from '@/features/customers'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import type { CustomerMapping } from '../domain/types'

defineProps<{ readonly: boolean; saving: boolean }>()
const codes = defineModel<CustomerMapping[]>({ required: true })
const customers = ref<Customer[]>([])
const loading = ref(false)
const error = ref('')
const customerNames = computed(() => new Map(customers.value.map(customer => [customer.code, customer.name])))
const newCustomer = ref<Pick<Customer, 'name'>>()
const customerError = ref('')

async function loadCustomers() {
  loading.value = true
  error.value = ''
  try {
    customers.value = await queryCustomers()
  } catch (cause) {
    error.value = getApiErrorDetail(cause)?.message ?? '客户列表加载失败'
  } finally {
    loading.value = false
  }
}

async function addCustomer() {
  if (!newCustomer.value || loading.value) return
  if (!newCustomer.value.name.trim()) {
    customerError.value = '请填写客户名称'
    return
  }
  loading.value = true
  customerError.value = ''
  try {
    const created = await createCustomer(newCustomer.value)
    customers.value.push(created)
    codes.value.push({ customer_code: created.code, customer_product_code: '' })
    newCustomer.value = undefined
    ElMessage.success('客户已创建，请填写并保存客编')
  } catch (cause) {
    customerError.value = showActionError(cause, '创建客户失败')
  } finally {
    loading.value = false
  }
}

onMounted(loadCustomers)
</script>

<template>
  <LoadErrorAlert :message="error" :loading="loading" @retry="loadCustomers" />
  <ElTable :data="codes" empty-text="暂未关联客户">
    <ElTableColumn label="客户名称">
      <template #default="{ row }">
        <template v-if="readonly">{{ customerNames.get(row.customer_code) ?? '—' }}</template>
        <ElSelect v-else :model-value="customerNames.has(row.customer_code) ? row.customer_code : undefined"
          filterable :disabled="loading || saving" placeholder="选择客户" @update:model-value="row.customer_code = $event">
          <ElOption v-for="customer in customers" :key="customer.code" :value="customer.code" :label="customer.name" />
        </ElSelect>
      </template>
    </ElTableColumn>
    <ElTableColumn label="客编">
      <template #default="{ row }">
        <template v-if="readonly">{{ row.customer_product_code }}</template>
        <ElInput v-else v-model="row.customer_product_code" maxlength="200" :disabled="saving" />
      </template>
    </ElTableColumn>
    <ElTableColumn v-if="!readonly" label="操作" width="90" class-name="table-actions" :show-overflow-tooltip="false">
      <template #default="{ $index }">
        <ElButton link type="danger" :disabled="saving" @click="codes.splice($index, 1)">删除</ElButton>
      </template>
    </ElTableColumn>
  </ElTable>
  <div v-if="!readonly" class="customer-actions">
    <ElButton :disabled="saving" @click="codes.push({ customer_code: '', customer_product_code: '' })">添加客编</ElButton>
    <ElButton v-permission="PRODUCT_PERMISSIONS.customerAdd" :disabled="saving || loading" @click="newCustomer = { name: '' }; customerError = ''">新建客户</ElButton>
  </div>
  <ComplexFormDialog :model-value="!!newCustomer" title="新建客户" @closed="newCustomer = undefined" size="complex" :busy="loading">
    <DialogSection title="基本资料">
      <ElForm v-if="newCustomer" :disabled="loading" label-position="top" @submit.prevent="addCustomer">
        <ElFormItem label="客户名称" required><ElInput v-model.trim="newCustomer.name" @input="customerError = ''" maxlength="200" /></ElFormItem>
        <ElAlert v-if="customerError" :title="customerError" type="error" :closable="false" />
      </ElForm>
    </DialogSection>
    <template #footer>
      <ElButton type="primary" :loading="loading" :disabled="!newCustomer?.name" @click="addCustomer">创建客户</ElButton>
    </template>
  </ComplexFormDialog>
</template>

<style scoped>
.customer-actions { margin-top: 12px; }
</style>
