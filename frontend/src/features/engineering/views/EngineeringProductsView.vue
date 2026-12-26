<script setup lang="ts">
import RefreshButton from '@/shared/layout/RefreshButton.vue'
import { invalidateQueries } from '@/shared/api/queryReuse'
import { formatFactoryCode } from '@/shared/format/factoryCode'
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import ResizableTable from '@/shared/table/ResizableTable.vue'
import DataTableCard from '@/shared/layout/DataTableCard.vue'
import { formatTimeCell } from '@/shared/format/dateTime'
import { useCompactViewport } from '@/shared/layout/useCompactViewport'
import PageHeader from '@/shared/layout/PageHeader.vue'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import { productVersionKey, productVersionStatusLabels, type ProductSummary } from '../domain/types'
import { useEngineeringProductsStore } from '../stores/engineeringProducts'
import { getApiErrorDetail } from '@/shared/api/request'
import { queryCustomers } from '@/features/customers'
import { PRODUCT_PERMISSIONS } from '@/app/permission/constants'

const compact = useCompactViewport()
const router = useRouter()
const store = useEngineeringProductsStore()
const { loading, products, total, productsError } = storeToRefs(store)
const keyword = ref('')
const customer = ref<string>()
const sortOrder = ref<'ascending' | 'descending' | null>('descending')
const page = ref(1)
const focusedProductCode = ref<string | null>(null)
function openVersion({ product_code, finishing_code, version }: ProductSummary) {
  return router.push({ name: 'engineering-product-edit', query: { product_code, finishing_code, version } })
}
let pageBeforeFocus = 1
const pageSize = 50
const customerOptions = ref<{ text: string; value: string }[]>([])
const customerLabels = computed(() => new Map(customerOptions.value.map(option => [option.value, option.text])))
const customerError = ref('')
const maxResults = pageSize * 100
async function loadCustomers() {
  customerError.value = ''
  try {
    const rows = await queryCustomers()
    customerOptions.value = rows.map(customer => ({ text: customer.name, value: customer.code }))
  } catch (error) {
    customerError.value = getApiErrorDetail(error)?.message ?? '客户选项加载失败'
  }
}

function load() {
  const code = focusedProductCode.value
  return store.loadProducts(page.value, pageSize, code ? '' : keyword.value.trim(), code ? undefined : customer.value || undefined, {
    product_code: code ?? undefined, sort_order: sortOrder.value ?? 'descending',
  })
}

const emptyText = computed(() => loading.value ? '加载产品中…'
  : keyword.value.trim() || customer.value ? '无匹配产品' : '暂无产品')

function sortProducts({ order }: { order: typeof sortOrder.value }) {
  sortOrder.value = order
}

function toggleProduct(productCode: string) {
  if (focusedProductCode.value === productCode) {
    focusedProductCode.value = null
    page.value = pageBeforeFocus
    return
  }
  pageBeforeFocus = page.value
  focusedProductCode.value = productCode
  page.value = 1
}

watch([keyword, customer], () => {
  focusedProductCode.value = null
  page.value = 1
})
watch(sortOrder, () => { page.value = 1 })
watch(total, count => {
  page.value = Math.min(page.value, Math.max(1, Math.ceil(count / pageSize)))
})

let timer: ReturnType<typeof setTimeout>
watch([page, keyword, customer, sortOrder, focusedProductCode], (_, previous) => {
  clearTimeout(timer)
  if (keyword.value !== previous[1]) timer = setTimeout(load, 300)
  else void load()
})
onScopeDispose(() => clearTimeout(timer))
onMounted(() => {
  void load()
  void loadCustomers()
})
</script>

<template>
  <main class="page-shell">
    <PageHeader section-name="工程管理" page-title="工程资料" />
    <DataTableCard class="content-card" v-model:search="keyword" search-placeholder="客户、客编、厂编、品名或表面效果">
      <template #title>产品目录</template>
      <template #actions>
        <RefreshButton :loading="loading" @refresh="invalidateQueries(); load()" />
        <ElButton v-permission="PRODUCT_PERMISSIONS.add" type="primary" @click="router.push('/products/new')">＋ 新建产品</ElButton>
      </template>
      <template #filters>
        <ElSelect v-model="customer" clearable filterable placeholder="全部客户" aria-label="客户">
          <ElOption v-for="option in customerOptions" :key="option.value" :label="option.text" :value="option.value" />
        </ElSelect>
      </template>
      <LoadErrorAlert :message="customerError" @retry="loadCustomers" />
      <ElAlert v-if="total > maxResults" :title="`共 ${total} 条，仅显示前 100 页，请缩小范围`" type="info" :closable="false" />
      <LoadErrorAlert :message="productsError" :loading="loading" @retry="load" />
      <ResizableTable width-key="engineering.products" v-loading="loading" :data="products" :row-key="productVersionKey"
        :default-sort="{ prop: 'updated_at', order: 'descending' }" :empty-text="emptyText"
        @sort-change="sortProducts">
        <ElTableColumn label="客户" min-width="200" column-key="customer_code">
          <template #default="{ row }">
            <span v-if="!row.customer_codes.length">未关联客户</span>
            <div v-for="item in row.customer_codes" :key="JSON.stringify([item.customer_code, item.customer_product_code])"
              :title="customerLabels.get(item.customer_code)">
              {{ customerLabels.get(item.customer_code) ?? '—' }}
            </div>
          </template>
        </ElTableColumn>
        <ElTableColumn label="客编" min-width="140" column-key="customer_product_code">
          <template #default="{ row }">
            <span v-if="!row.customer_codes.length">—</span>
            <div v-for="item in row.customer_codes" :key="JSON.stringify([item.customer_code, item.customer_product_code])"
              :title="item.customer_product_code">
              {{ item.customer_product_code }}
            </div>
          </template>
        </ElTableColumn>
        <ElTableColumn label="厂编" min-width="160" class-name="data-reference">
          <template #default="{ row }">{{ formatFactoryCode(row) }}</template>
        </ElTableColumn>
        <ElTableColumn prop="product_name" label="产品" min-width="200" class-name="data-primary">
          <template #default="{ row }">
            <ElButton link type="primary" class="record-title product-scope"
              :aria-pressed="focusedProductCode === row.product_code"
              :title="focusedProductCode === row.product_code ? '恢复产品目录' : '查看全部表面效果和版本'"
              @click="toggleProduct(row.product_code)">{{ row.product_name }}</ElButton>
          </template>
        </ElTableColumn>
        <ElTableColumn prop="finishing_name" label="表面效果" min-width="128" />
        <ElTableColumn label="状态" width="92">
          <template #default="{ row }">
            <ElTag size="small" :type="row.state === 'published' ? 'success' : 'warning'" effect="light">
              {{ productVersionStatusLabels[(row as ProductSummary).state] }}
            </ElTag>
          </template>
        </ElTableColumn>
        <ElTableColumn sortable="custom" prop="updated_at" label="更新时间" width="156" :formatter="formatTimeCell" />
        <ElTableColumn label="操作" width="90" :fixed="compact ? false : 'right'" class-name="table-actions" :show-overflow-tooltip="false">
          <template #default="{ row }">
            <div class="row-actions">
              <ElButton
                v-permission="PRODUCT_PERMISSIONS.view"
                link
                @click="openVersion(row)"
              >查看</ElButton>
            </div>
          </template>
        </ElTableColumn>
      </ResizableTable>
      <ElPagination
        v-model:current-page="page"
        class="pagination"
        layout="prev, pager, next, total"
        :page-size="pageSize"
        :total="Math.min(total, maxResults)"
      />
    </DataTableCard>
  </main>
</template>

<style scoped>
.page-shell { padding: 32px; }
.product-scope[aria-pressed="true"] { text-decoration: underline; text-underline-offset: 4px; }
.row-actions { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 12px; }
.row-actions :deep(.el-button) { margin: 0; }
.pagination { margin-top: 24px; }
@media (max-width: 760px) { .page-shell { padding: 24px 16px; }   }
</style>
