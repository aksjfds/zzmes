import { computed, reactive, ref, shallowRef } from 'vue'
import type { AssemblyBomItem, CreateProductPayload, ProcessFlow, ProductEditionDetail } from '../domain/types'
import { PROCESS_FLOW_SCHEMA_VERSION } from '@/shared/process-flow/types'
import { toCanvas, toProductRoute } from '../domain/productRoute'
import { createProduct, updateProduct } from '../api/engineeringProducts'

export type Section = 'detail' | 'customer-codes' | 'bom' | 'assembly-bom' | 'route'

function newProduct(): CreateProductPayload {
  return {
    product_code: '', product_name: '', version: 'A', edition: '01', customer_codes: [],
    bom_items: [{ part_code: '', part_name: '', usage_quantity: 1, remark: null }],
  }
}

export function useProductEditorForm() {
  const product = shallowRef<ProductEditionDetail>()
  const form = reactive(newProduct())
  const assemblies = ref<AssemblyBomItem[]>([])
  const flow = ref<ProcessFlow>({ schema_version: PROCESS_FLOW_SCHEMA_VERSION, nodes: [], edges: [] })
  const section = ref<Section>()
  const snapshot = ref('')
  const serialized = computed(() => JSON.stringify([form, assemblies.value, flow.value]))
  const dirty = computed(() => snapshot.value !== serialized.value)

  function apply(detail?: ProductEditionDetail) {
    const graph = detail && toCanvas(detail)
    product.value = detail
    section.value = undefined
    Object.assign(form, detail ? {
      product_code: detail.product_code, version: detail.version, edition: detail.edition, product_name: detail.product_name,
      customer_codes: detail.customer_codes.map(item => ({ ...item })),
      bom_items: detail.bom_items.map(item => ({ ...item })),
    } : newProduct())
    assemblies.value = detail?.assembly_bom_items.map(item => ({ ...item })) ?? []
    flow.value = graph ?? { schema_version: PROCESS_FLOW_SCHEMA_VERSION, nodes: [], edges: [] }
    snapshot.value = serialized.value
  }

  function validatedBom() {
    if (!form.bom_items.length) throw new Error('请至少填写一个配件')
    const codes = new Set<string>()
    return form.bom_items.map(({ part_code, part_name, usage_quantity, remark }, index) => {
      const code = part_code.trim()
      if (!code || !part_name.trim() || !Number.isSafeInteger(usage_quantity) || usage_quantity < 1) {
        throw new Error(`请检查第 ${index + 1} 行的配件厂编、名称和用量`)
      }
      if (codes.has(code)) throw new Error(`配件厂编重复：${code}`)
      codes.add(code)
      return { part_code: code, part_name: part_name.trim(), usage_quantity, remark: remark?.trim() || null }
    })
  }

  function validatedMappings() {
    return form.customer_codes.map(({ customer_code, customer_product_code }) => {
      if (!customer_code || !customer_product_code.trim()) throw new Error('请补全客户和客编，或删除空行')
      return { customer_code, customer_product_code: customer_product_code.trim() }
    })
  }

  function save() {
    const current = product.value
    if (!current) {
      if (!form.product_code.trim() || !form.product_name.trim() || !form.version.trim() || !/^\d{2,}$/.test(form.edition)) {
        throw new Error('请填写厂编、品名、版本和版号（至少两位数字）')
      }
      return createProduct({ ...form, customer_codes: validatedMappings(), bom_items: validatedBom() })
    }
    switch (section.value) {
      case 'detail':
        if (!form.product_name.trim()) throw new Error('请填写产品名称')
        return updateProduct(current, 'detail', { product_name: form.product_name.trim() })
      case 'customer-codes':
        return updateProduct(current, 'customer-codes', { customer_codes: validatedMappings() })
      case 'bom':
        return updateProduct(current, 'bom', { bom_items: validatedBom() })
      case 'assembly-bom': {
        const items = assemblies.value.flatMap((item, index) => {
          const original = current.assembly_bom_items[index]!
          const assembly_name = item.assembly_name.trim()
          const code = item.assembly_code.trim()
          if (!assembly_name || !code) throw new Error('请填写装配体厂编和名称')
          if (original.assembly_code === code && original.assembly_name === assembly_name) return []
          return [{
            assembly_code: original.assembly_code,
            new_assembly_code: original.assembly_code === code ? undefined : code,
            assembly_name: original.assembly_name === assembly_name ? undefined : assembly_name,
          }]
        })
        if (!items.length) throw new Error('装配体未变更')
        return updateProduct(current, 'assembly-bom', { items })
      }
      case 'route':
        return updateProduct(current, 'route', toProductRoute(flow.value, current.route))
      default:
        throw new Error('请先选择编辑区域')
    }
  }

  apply()
  return { form, product, assemblies, flow, section, dirty, apply, save }
}
