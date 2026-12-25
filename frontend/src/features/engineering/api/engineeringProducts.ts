import { service } from '@/shared/api/request'
import type {
  AssemblyBomLabelUpdate, BomItem, CreateProductPayload, CustomerMapping,
  ProductChoice, ProductEdition, ProductEditionDetail, ProductEditionKey, ProductRoute, ProductSummary,
} from '../domain/types'

type DetailEnvelope = { data: ProductEditionDetail }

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

function editionParams({ product_code, version, edition }: ProductEditionKey) {
  return { product_code, version, edition }
}

export async function queryProductEdition(key: ProductEditionKey, signal?: AbortSignal, lookup?: 'catalog' | 'dialog') {
  const response = await service.get<DetailEnvelope>('/products/detail', { params: editionParams(key), signal, catalogLookup: lookup === 'catalog', dialogLookup: lookup === 'dialog' })
  return response.data.data
}

export async function queryProductEditions(product_code: string) {
  const response = await service.get<{ data: ProductEdition[] }>('/products/editions', { params: { product_code } })
  return response.data.data
}

export async function createProduct(payload: CreateProductPayload) {
  const response = await service.post<DetailEnvelope>('/products', payload)
  return response.data.data
}

export async function createProductVersion(source: ProductSummary, version: string, edition: string) {
  const response = await service.post<DetailEnvelope>('/products/versions', {
    expected_revision: source.revision, source_version: source.version, source_edition: source.edition, version, edition,
  }, { params: { product_code: source.product_code } })
  return response.data.data
}

export async function createProductEdition(source: ProductSummary, edition: string, copyRoute: boolean) {
  const response = await service.post<DetailEnvelope>('/products/editions', {
    expected_revision: source.revision, source_edition: copyRoute ? source.edition : null, edition,
  }, { params: { product_code: source.product_code, version: source.version } })
  return response.data.data
}

export async function publishProductEdition(product: ProductSummary) {
  const response = await service.post<DetailEnvelope>('/products/editions/publish', {
    expected_revision: product.revision,
  }, { params: editionParams(product) })
  return response.data.data
}

type ProductUpdate = {
  detail: { product_name: string }
  'customer-codes': { customer_codes: CustomerMapping[] }
  bom: { bom_items: BomItem[] }
  'assembly-bom': { items: AssemblyBomLabelUpdate[] }
  route: ProductRoute
}

export async function updateProduct<K extends keyof ProductUpdate>(product: ProductSummary, section: K, payload: ProductUpdate[K]) {
  const response = await service.put<DetailEnvelope>(`/products/${section}`, {
    ...payload, expected_revision: product.revision,
  }, { params: editionParams(product) })
  return response.data.data
}
