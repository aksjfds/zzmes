type ProductVersion = { product_code: string; finishing_code: string; version: string }

export function formatFactoryCode(product: ProductVersion): string {
  return `${product.product_code}-${product.finishing_code}${product.version}`
}

export function hasProductVersion(row: Record<string, unknown>): row is Record<string, unknown> & ProductVersion {
  return ['product_code', 'finishing_code', 'version'].every(key => typeof row[key] === 'string' && row[key] !== '')
}

export function factoryCodeFields(row: Record<string, unknown>) {
  if (!hasProductVersion(row)) return row
  const { finishing_code, version, ...fields } = row
  return { ...fields, product_code: formatFactoryCode(row) }
}
