import { service } from '@/shared/api/request'
import type {
  AssemblyBomLabelUpdate, BomItem, CreateProductPayload, CustomerMapping,
  ProductChoice, ProductFinishing, ProductVersion, ProductVersionDetail, ProductVersionKey, ProductRoute, ProductSummary,
} from '../domain/types'

type DetailEnvelope = { data: ProductVersionDetail }

export async function queryCustomerCodes(customer_code: string, keyword: string, signal: AbortSignal) {
  const response = await service.get<{ data: ProductChoice[] }>('/products/customer-codes', {
    params: { customer_code, keyword, limit: 100 }, signal, catalogLookup: true,
  })
  return response.data.data
}

export type ProductDirectoryOptions = {
  product_code?: string
  sort_order?: 'ascending' | 'descending'
}

export async function queryProducts(
  page: number, pageSize: number, keyword?: string, customer_code?: string,
  published_only = false, options?: ProductDirectoryOptions,
) {
  const response = await service.get<{ data: ProductSummary[]; total: number }>('/products', {
    catalogLookup: published_only, params: { page, page_size: pageSize, keyword, customer_code, published_only, ...options },
  })
  return { items: response.data.data, total: response.data.total }
}

function versionParams({ product_code, finishing_code, version }: ProductVersionKey) {
  return { product_code, finishing_code, version }
}

export async function queryProductVersion(key: ProductVersionKey, signal?: AbortSignal, lookup?: 'catalog' | 'dialog') {
  const response = await service.get<DetailEnvelope>('/products/detail', { params: versionParams(key), signal, catalogLookup: lookup === 'catalog', dialogLookup: lookup === 'dialog' })
  return response.data.data
}

export async function queryProductVersions(product_code: string) {
  const response = await service.get<{ data: ProductVersion[] }>('/products/versions', { params: { product_code } })
  return response.data.data
}

export async function createProduct(payload: CreateProductPayload) {
  const response = await service.post<DetailEnvelope>('/products', payload)
  return response.data.data
}

export async function createProductFinishing(source: ProductSummary, finishing: ProductFinishing, version: string) {
  const response = await service.post<DetailEnvelope>('/products/finishings', {
    expected_revision: source.revision, source_finishing_code: source.finishing_code, source_version: source.version, ...finishing, version,
  }, { params: { product_code: source.product_code } })
  return response.data.data
}

export async function createProductVersion(source: ProductSummary, version: string, copyRoute: boolean) {
  const response = await service.post<DetailEnvelope>('/products/versions', {
    expected_revision: source.revision, source_version: copyRoute ? source.version : null, version,
  }, { params: { product_code: source.product_code, finishing_code: source.finishing_code } })
  return response.data.data
}

export async function publishProductVersion(product: ProductSummary) {
  const response = await service.post<DetailEnvelope>('/products/versions/publish', {
    expected_revision: product.revision,
  }, { params: versionParams(product) })
  return response.data.data
}

type ProductUpdate = {
  detail: { product_name: string; finishing_name: string }
  'customer-codes': { customer_codes: CustomerMapping[] }
  bom: { bom_items: BomItem[] }
  'assembly-bom': { items: AssemblyBomLabelUpdate[] }
  route: ProductRoute
}

export async function updateProduct<K extends keyof ProductUpdate>(product: ProductSummary, section: K, payload: ProductUpdate[K]) {
  const response = await service.put<DetailEnvelope>(`/products/${section}`, {
    ...payload, expected_revision: product.revision,
  }, { params: versionParams(product) })
  return response.data.data
}
