type ProductEdition = { product_code: string; version: string; edition: string }

export function formatFactoryCode(product: ProductEdition): string {
  return `${product.product_code}-${product.version}${product.edition}`
}

export function hasProductEdition(row: Record<string, unknown>): row is Record<string, unknown> & ProductEdition {
  return ['product_code', 'version', 'edition'].every(key => typeof row[key] === 'string' && row[key] !== '')
}

export function factoryCodeFields(row: Record<string, unknown>) {
  if (!hasProductEdition(row)) return row
  const { version, edition, ...fields } = row
  return { ...fields, product_code: formatFactoryCode(row) }
}
