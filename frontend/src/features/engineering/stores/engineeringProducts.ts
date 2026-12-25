import { ref } from 'vue'
import { defineStore } from 'pinia'
import { getApiErrorDetail } from '@/shared/api/request'
import { queryProducts, type ProductDirectoryOptions } from '../api/engineeringProducts'
import type { ProductSummary } from '../domain/types'

export const useEngineeringProductsStore = defineStore('engineeringProducts', () => {
  const products = ref<ProductSummary[]>([])
  const total = ref(0)
  const loading = ref(false)
  const productsError = ref('')
  let productsRequest = 0

  async function loadProducts(page: number, pageSize: number, keyword: string, customerCode: string | undefined, options: ProductDirectoryOptions) {
    const request = ++productsRequest
    loading.value = true
    productsError.value = ''
    try {
      const result = await queryProducts(page, pageSize, keyword, customerCode, false, options)
      if (request !== productsRequest) return
      products.value = result.items
      total.value = result.total
    } catch (error) {
      if (request !== productsRequest) return
      products.value = []
      productsError.value = getApiErrorDetail(error)?.message || '产品列表加载失败'
    } finally {
      if (request === productsRequest) loading.value = false
    }
  }

  return { loadProducts, loading, products, total, productsError }
})
