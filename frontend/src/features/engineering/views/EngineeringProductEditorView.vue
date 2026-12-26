<script setup lang="ts">
import { errorMessage, showActionError } from '@/shared/feedback/actionMessage'
import { computed, onScopeDispose, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDiscardConfirm } from '@/shared/dialog'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail } from '@/shared/api/request'
import { PRODUCT_PERMISSIONS } from '@/app/permission/constants'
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
  createProductVersion, createProductFinishing, publishProductVersion, queryProductVersion, queryProductVersions,
} from '../api/engineeringProducts'
import type { ProductFinishing, ProductVersion, ProductVersionDetail, ProductVersionKey } from '../domain/types'

const confirmDiscard = useDiscardConfirm()
const route = useRoute()
const router = useRouter()
const creating = computed(() => route.name === 'engineering-product-create')
const versions = ref<ProductVersion[]>([])
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const flowEditor = ref<InstanceType<typeof ProcessFlowEditor>>()
const { form, assemblies, product, section, flow, dirty, apply, save } = useProductEditorForm()
const busy = computed(() => saving.value || Boolean(section.value))
const editingBom = computed(() => section.value === 'bom')
const editingCustomers = computed(() => section.value === 'customer-codes')
const editableAssemblies = computed(() => {
  const outputs = new Set(product.value?.route.nodes.map(node => node.assembly_code))
  return product.value?.assembly_bom_items.map(item => outputs.has(item.assembly_code)) ?? []
})
const draft = computed(() => product.value?.state === 'draft')
const finishingPublished = computed(() => versions.value.some(item => item.finishing_code === form.finishing_code && item.state === 'published'))
let request = 0

useUnsavedChangesGuard(dirty, computed(() => saving.value))

function openVersion({ product_code, finishing_code, version }: ProductVersionKey) {
  return router.replace({ name: 'engineering-product-edit', query: { product_code, finishing_code, version } })
}

async function load() {
  const current = ++request
  loadError.value = ''
  versions.value = []
  apply()
  if (creating.value) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const { product_code, finishing_code, version } = route.query
    if (typeof product_code !== 'string' || typeof finishing_code !== 'string' || typeof version !== 'string') {
      throw new Error('请在目录选择厂编、表面效果编号和版本')
    }
    const [detail, list] = await Promise.all([
      queryProductVersion({ product_code, finishing_code, version }), queryProductVersions(product_code),
    ])
    if (request !== current) return
    versions.value = list
    apply(detail)
  } catch (error) {
    if (request === current) loadError.value = errorMessage(error, '工程资料加载失败')
  } finally {
    if (request === current) loading.value = false
  }
}

const savedMessages: Record<Section, string> = {
  detail: '基础信息已保存',
  'customer-codes': '客编关联已保存',
  bom: '配件已保存',
  'assembly-bom': '装配体已保存',
  route: '流程图草稿已保存',
}

async function commit(action: () => Promise<ProductVersionDetail>, success: string, navigate = false) {
  if (loading.value || saving.value) return false
  saving.value = true
  try {
    const detail = await action()
    const savedRoute = section.value === 'route'
    apply(detail)
    // 名称由当前表面效果编号的所有版本共享，发布状态只属于所选版本。
    for (const item of versions.value) {
      if (item.finishing_code !== detail.finishing_code) continue
      item.finishing_name = detail.finishing_name
      if (item.version === detail.version) item.state = detail.state
    }
    if (savedRoute && detail.draft_error) {
      ElMessage.warning('已存草稿，发布前请修正流程图')
    } else {
      ElMessage.success(success)
    }
    if (navigate) {
      saving.value = false
      await openVersion(detail)
    }
    return true
  } catch (error) {
    showActionError(error, '工程资料保存失败')
    const element = getApiErrorDetail(error)?.element_id
    if (element && (section.value === 'route' || !section.value)) {
      flowEditor.value?.focusElement(element)
    }
    return false
  } finally {
    saving.value = false
  }
}

function createDraft(finishing: ProductFinishing | null, version: string, copy: boolean) {
  const source = product.value!
  return commit(() => finishing === null
    ? createProductVersion(source, version, copy)
    : createProductFinishing(source, finishing, version), finishing === null ? '新版本草稿已创建' : '新表面效果草稿已创建', true)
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
      <template v-if="creating">
        <section class="editor-card">
          <header><h2>基础信息</h2></header>
          <ElForm label-position="top" :disabled="saving" class="form-grid" @submit.prevent>
            <ElFormItem label="厂编" required><ElInput v-model.trim="form.product_code" maxlength="200" /></ElFormItem>
            <ElFormItem label="产品名称" required><ElInput v-model="form.product_name" maxlength="200" /></ElFormItem>
            <ElFormItem label="表面效果编号" required><ElInput v-model.trim="form.finishing_code" maxlength="100" /></ElFormItem>
            <ElFormItem label="表面效果" required><ElInput v-model.trim="form.finishing_name" maxlength="100" placeholder="如 哑光黑" /></ElFormItem>
            <ElFormItem label="版本" required><ElInput v-model.trim="form.version" maxlength="100" /></ElFormItem>
          </ElForm>
          <header><h2>客户与客编</h2></header>
          <ProductCustomerCodes v-model="form.customer_codes" :readonly="false" :saving="saving" />
        </section>
        <section class="editor-card">
          <BomEditor v-model="form.bom_items" :factory-code="form.product_code" :product-name="form.product_name"
            :finishing-name="form.finishing_name" :saving="saving" />
        </section>
      </template>
      <ProductVersionsCard v-else-if="product" :key="route.fullPath" :versions="versions" :selected="product" :busy="busy"
        :create="createDraft" @select="openVersion" :publish-version="() => commit(() => publishProductVersion(product!), '已发布，流程图已锁定')">
        <template #actions>
          <ElButton v-if="!busy" v-permission="PRODUCT_PERMISSIONS.edit" @click="section = 'detail'">编辑资料</ElButton>
          <template v-if="section === 'detail'">
            <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="saveChanges">保存</ElButton>
            <ElButton :disabled="saving" @click="cancel">取消</ElButton>
          </template>
        </template>
        <template v-if="section === 'detail'" #default>
          <ElForm label-position="top" :disabled="saving" class="form-grid edit-grid" @submit.prevent>
            <ElFormItem label="产品名称" required><ElInput v-model="form.product_name" maxlength="200" /></ElFormItem>
            <ElFormItem label="表面效果" required><ElInput v-model.trim="form.finishing_name" maxlength="100" /></ElFormItem>
          </ElForm>
        </template>
      </ProductVersionsCard>

      <template v-if="product">
        <section class="editor-card card-motion">
          <header>
            <h2>客户与客编</h2>
            <ElButton v-if="!busy" v-permission="PRODUCT_PERMISSIONS.codes" @click="section = 'customer-codes'">编辑客编</ElButton>
            <div v-if="section === 'customer-codes'">
              <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="saveChanges">保存</ElButton>
              <ElButton :disabled="saving" @click="cancel">取消</ElButton>
            </div>
          </header>
          <ProductCustomerCodes v-model="form.customer_codes" :readonly="!editingCustomers" :saving="saving" />
        </section>

        <section class="editor-card card-motion">
          <BomEditor v-model="form.bom_items" :factory-code="form.product_code" :product-name="form.product_name"
            :finishing-name="form.finishing_name" :readonly="!editingBom" :can-save="section === 'bom'" :structure-locked="finishingPublished"
            :dirty="dirty" :saving="saving" @save="saveChanges">
            <template v-if="!busy" #view-actions>
              <ElButton v-permission="PRODUCT_PERMISSIONS.bom" @click="section = 'bom'">编辑配件</ElButton>
            </template>
            <template v-if="section === 'bom'" #edit-actions>
              <ElButton :disabled="saving" @click="cancel">取消</ElButton>
            </template>
          </BomEditor>
        </section>

        <AssemblyBomCard v-model:items="assemblies" :finishing-name="form.finishing_name" :editable="section === 'assembly-bom'"
          :saving="saving" :structure-locked="finishingPublished" :editable-rows="editableAssemblies">
          <template #actions>
            <ElButton v-if="draft && !busy && editableAssemblies.some(Boolean)" v-permission="PRODUCT_PERMISSIONS.assemblyBom"
              @click="section = 'assembly-bom'">编辑装配体</ElButton>
            <template v-if="section === 'assembly-bom'">
              <ElButton type="primary" :disabled="!dirty" :loading="saving" @click="saveChanges">保存</ElButton>
              <ElButton :disabled="saving" @click="cancel">取消</ElButton>
            </template>
          </template>
        </AssemblyBomCard>

        <ElAlert v-if="product.draft_error && section !== 'route'" type="warning" :closable="false"
          title="草稿已保存，发布前请修正流程图" :description="product.draft_error" />
        <ProcessFlowEditor ref="flowEditor" v-model="flow" :bom-items="product.bom_items"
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
    </template>
  </main>
</template>

<style scoped>
.editor-page { min-width: 0; padding: var(--erp-page-gutter, 24px); }
.editor-page > :not(:first-child) + * { margin-top: 24px; }
.editor-card { min-width: 0; padding: 24px; border: 1px solid var(--erp-border); border-radius: var(--erp-radius-lg); background: var(--erp-surface); box-shadow: var(--erp-shadow-sm); }
.editor-card > header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 16px; }
h2 { font-size: 20px; margin: 0; }
.form-grid { display: grid; grid-template-columns: 1fr 1.5fr 0.7fr 1.2fr 0.7fr; gap: 0 24px; }
.form-grid > * { min-width: 0; }
.edit-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.edit-grid > * { margin-bottom: 0; }
@media (max-width: 900px) {
  .editor-page { padding: 16px; }
  .editor-card { padding: 16px; }
  .form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
