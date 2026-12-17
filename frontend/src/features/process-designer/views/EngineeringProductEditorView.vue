<script setup lang="ts">
import { showActionError } from '@/shared/feedback/actionMessage'
import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDiscardConfirm } from '@/shared/dialog'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/api/request'
import { PRODUCT_PERMISSIONS } from '@/permission/constants'
import LoadErrorAlert from '@/shared/feedback/LoadErrorAlert.vue'
import PageHeader from '@/shared/layout/PageHeader.vue'
import AssemblyBomCard from '../components/AssemblyBomCard.vue'
import BomEditor from '../components/BomEditor.vue'
import ProductCustomerCodes from '../components/ProductCustomerCodes.vue'
import ProcessFlowEditor from '../components/ProcessFlowEditor.vue'
import ProductVersionsCard from '../components/ProductVersionsCard.vue'
import { useProductEditorForm, type Section } from '../composables/useProductEditorForm'
import { useUnsavedChangesGuard } from '../composables/useUnsavedChangesGuard'
import {
  createProductEdition, createProductVersion, publishProductEdition, queryProductEdition, queryProductEditions,
} from '../api/engineeringProducts'
import type { ProductEdition, ProductEditionDetail, ProductEditionKey } from '../domain/types'

const confirmDiscard = useDiscardConfirm()
const route = useRoute()
const router = useRouter()
const creating = computed(() => route.name === 'engineering-product-create')
const editions = ref<ProductEdition[]>([])
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const flowEditor = ref<InstanceType<typeof ProcessFlowEditor>>()
const { form, assemblies, product, section, flow, dirty, apply, save } = useProductEditorForm()
const busy = computed(() => saving.value || Boolean(section.value))
const editingBom = computed(() => creating.value || section.value === 'bom')
const editingCustomers = computed(() => creating.value || section.value === 'customer-codes')
const editingName = computed(() => creating.value || section.value === 'detail')
const editableAssemblies = computed(() => {
  const outputs = new Set(product.value?.route.nodes.map(node => node.assembly_code))
  return product.value?.assembly_bom_items.map(item => outputs.has(item.assembly_code)) ?? []
})
const draft = computed(() => product.value?.state === 'draft')
const versionPublished = computed(() => editions.value.some(item => item.version === form.version && item.state === 'published'))
let request = 0

useUnsavedChangesGuard(dirty, computed(() => saving.value))

function openEdition({ product_code, version, edition }: ProductEditionKey) {
  return router.replace({ name: 'engineering-product-edit', query: { product_code, version, edition } })
}

function message(error: unknown) {
  return getApiErrorDetail(error)?.message ?? (error instanceof Error ? error.message : '工程资料操作失败')
}

async function load() {
  const current = ++request
  loadError.value = ''
  editions.value = []
  apply()
  if (creating.value) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const { product_code, version, edition } = route.query
    if (typeof product_code !== 'string' || typeof version !== 'string' || typeof edition !== 'string') {
      throw new Error('请在目录选择厂编、版本和版号')
    }
    const [detail, list] = await Promise.all([
      queryProductEdition({ product_code, version, edition }), queryProductEditions(product_code),
    ])
    if (request !== current) return
    editions.value = list
    apply(detail)
  } catch (error) {
    if (request === current) loadError.value = message(error)
  } finally {
    if (request === current) loading.value = false
  }
}

const savedMessages: Record<Section, string> = {
  detail: '产品名称已保存',
  'customer-codes': '客编关联已保存',
  bom: '配件已保存',
  'assembly-bom': '装配体已保存',
  route: '流程图草稿已保存',
}

async function commit(action: () => Promise<ProductEditionDetail>, success: string, navigate = false) {
  if (loading.value || saving.value) return false
  saving.value = true
  try {
    const detail = await action()
    const savedRoute = section.value === 'route'
    apply(detail)
    const edition = editions.value.find(item => item.version === detail.version && item.edition === detail.edition)
    if (edition) edition.state = detail.state
    if (savedRoute && detail.draft_error) {
      ElMessage.warning('已存草稿，发布前请修正流程图')
    } else {
      ElMessage.success(success)
    }
    if (navigate) {
      saving.value = false
      await openEdition(detail)
    }
    return true
  } catch (error) {
    showActionError(error, message(error))
    const element = getApiErrorDetail(error)?.element_id
    if (element && (section.value === 'route' || !section.value)) flowEditor.value?.focusElement(element)
    return false
  } finally {
    saving.value = false
  }
}

function createDraft(version: string | null, edition: string, copy: boolean) {
  const source = product.value!
  return commit(() => version === null
    ? createProductEdition(source, edition, copy)
    : createProductVersion(source, version, edition), version === null ? '新版号草稿已创建' : '新版本草稿已创建', true)
}

function saveChanges() {
  return commit(() => {
    if (section.value === 'route' && flowEditor.value) flow.value = flowEditor.value.getGraphData()
    return save()
  }, section.value ? savedMessages[section.value] : '工程产品已创建', creating.value)
}

async function cancel() {
  if (dirty.value && !await confirmDiscard()) return
  apply(product.value)
}

watch(() => route.fullPath, load, { immediate: true })
onScopeDispose(() => { request++ })
</script>

<template>
  <main class="editor-page">
    <PageHeader section-name="工程资料" :page-title="creating ? '新建产品' : product?.product_name || '产品工程资料'">
      <template #actions>
        <ElButton :disabled="saving" @click="router.push('/products')">返回目录</ElButton>
        <ElButton v-if="creating" v-permission="PRODUCT_PERMISSIONS.add" type="primary" :loading="saving" @click="saveChanges">保存产品</ElButton>
      </template>
    </PageHeader>
    <LoadErrorAlert :message="loadError" :loading="loading" @retry="load" />
    <ElSkeleton v-if="loading" :rows="6" animated />
    <template v-else-if="!loadError">
      <ProductVersionsCard v-if="product" :key="route.fullPath" :editions="editions" :selected="product" :busy="busy"
        :create="createDraft" @select="openEdition" :publish-edition="() => commit(() => publishProductEdition(product!), '已发布，流程图已锁定')" />

      <section class="editor-card">
        <header>
          <h2>基础信息</h2>
          <ElButton v-if="product && !busy" v-permission="PRODUCT_PERMISSIONS.edit" @click="section = 'detail'">编辑品名</ElButton>
          <div v-if="section === 'detail'">
            <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="saveChanges">保存</ElButton>
            <ElButton :disabled="saving" @click="cancel">取消</ElButton>
          </div>
        </header>
        <ElForm label-position="top" :disabled="saving" class="form-grid" @submit.prevent>
          <ElFormItem label="厂编" required><ElInput v-model.trim="form.product_code" maxlength="200" :readonly="!creating" /></ElFormItem>
          <ElFormItem label="产品名称" required><ElInput v-model="form.product_name" maxlength="200" :readonly="!editingName" /></ElFormItem>
          <ElFormItem label="版本" required><ElInput v-model.trim="form.version" maxlength="100" :readonly="!creating" /></ElFormItem>
          <ElFormItem label="版号" required><ElInput v-model.trim="form.edition" maxlength="100" :readonly="!creating" /></ElFormItem>
        </ElForm>
        <header>
          <h2>版本客编</h2>
          <ElButton v-if="product && !busy" v-permission="PRODUCT_PERMISSIONS.edit" @click="section = 'customer-codes'">编辑客编</ElButton>
          <div v-if="section === 'customer-codes'">
            <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="saveChanges">保存</ElButton>
            <ElButton :disabled="saving" @click="cancel">取消</ElButton>
          </div>
        </header>
        <ProductCustomerCodes v-model="form.customer_codes" :readonly="!editingCustomers" :saving="saving" />
      </section>

      <section class="editor-card">
        <BomEditor v-model="form.bom_items" :factory-code="form.product_code" :product-name="form.product_name"
          :version-value="form.version" :readonly="!editingBom" :can-save="section === 'bom'" :structure-locked="versionPublished"
          :dirty="dirty" :saving="saving" @save="saveChanges">
          <template v-if="!busy" #view-actions>
            <ElButton v-permission="PRODUCT_PERMISSIONS.bom" @click="section = 'bom'">编辑配件</ElButton>
          </template>
          <template v-if="section === 'bom'" #edit-actions>
            <ElButton :disabled="saving" @click="cancel">取消</ElButton>
          </template>
        </BomEditor>
      </section>

      <AssemblyBomCard v-if="product" v-model:items="assemblies" :version-value="form.version" :editable="section === 'assembly-bom'"
        :saving="saving" :structure-locked="versionPublished" :editable-rows="editableAssemblies">
        <template #actions>
          <ElButton v-if="draft && !busy && editableAssemblies.some(Boolean)" v-permission="PRODUCT_PERMISSIONS.assemblyBom"
            @click="section = 'assembly-bom'">编辑装配体</ElButton>
          <template v-if="section === 'assembly-bom'">
            <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="saveChanges">保存</ElButton>
            <ElButton :disabled="saving" @click="cancel">取消</ElButton>
          </template>
        </template>
      </AssemblyBomCard>

      <ElAlert v-if="product?.draft_error && section !== 'route'" type="warning" :closable="false"
        title="草稿已保存，发布前请修正流程图" :description="product.draft_error" />
      <ProcessFlowEditor v-if="product" ref="flowEditor" v-model="flow" :bom-items="product.bom_items"
        :readonly="section !== 'route'" :inert="saving">
        <template v-if="draft && !busy" #view-actions>
          <ElButton v-permission="PRODUCT_PERMISSIONS.flowEdit" @click="section = 'route'">编辑流程图</ElButton>
        </template>
        <template #actions="{ disabled }">
          <ElButton type="primary" :disabled="disabled || (!dirty && !product.draft_error)" :loading="saving" @click="saveChanges">保存草稿</ElButton>
          <ElButton :disabled="saving" @click="cancel">取消</ElButton>
        </template>
      </ProcessFlowEditor>
    </template>
  </main>
</template>

<style scoped>
.editor-page { padding: 32px; }
.editor-card { padding: 24px; margin-bottom: 24px; border: 1px solid var(--erp-border); border-radius: 12px; background: var(--erp-surface); box-shadow: var(--erp-shadow-sm); }
header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; }
h2 { font-size: 20px; margin: 0; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 24px; }
@media (max-width: 760px) {
  .editor-page { padding: 16px; }
  .editor-card { padding: 14px; }
  .form-grid { grid-template-columns: 1fr; }
}
</style>
