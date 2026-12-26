import sections from 'virtual:table-dictionary'

const lengths: Record<string, string> = {
  'product_finishing.finishing_name': '1–100',
  'product_version.version': '至少 2 位数字',
  'operation_ledger.request_digest': '64 位',
  'operation_ledger.receipt_note': '去首尾空格后 1–1000',
  'operation_reversal.reason': '去首尾空格后 1–500',
  'purchase_receipt.note': '最多 1000',
  'stock_progress.content_digest': '32 字节',
}

// 工程产品录入上限来自 backend/src/schemas/engineering.py，独立于数据库 CHECK。
const engineeringLimits: Record<string, number> = {
  'product.code': 200, 'product.product_name': 200,
  'product_finishing.finishing_code': 100, 'product_finishing.finishing_name': 100,
  'product_version.version': 100, 'product_mapping.customer_product_code': 200,
  'product_part.code': 200, 'product_part.part_name': 200, 'product_part_bom.remark': 1000,
  'product_assembly.code': 256, 'product_assembly.assembly_name': 500, 'product_assembly.remark': 1000,
}

export const groups = sections.map(section => {
  const [heading, ...blocks] = section.split(/^### /m)
  const tables = blocks.map(block => {
    const [header, ...lines] = block.trim().split('\n')
    const [, title, name] = header!.match(/^[\d.]+ (.+) `(\w+)`$/)!
    const rules = lines.filter(line => !line.startsWith('|'))
    const primary = rules.find(line => line.includes('PRIMARY KEY'))?.match(/PRIMARY KEY \(([^)]+)\)/)?.[1]?.split(', ')
    const fields = lines.filter(line => line.startsWith('|')).map(line => {
      const [, code, type, nullable, initial, description] = line.replaceAll('`', '').split('|').map(value => value.trim())
      const key = name + '.' + code
      return {
        code, type, nullable, initial, description, primary: primary?.includes(code!),
        length: lengths[key] ?? (type === 'text' ? '未设上限' : '—'),
        limit: engineeringLimits[key],
      }
    })
    return { title: title!, name: name!, fields, rules, search: [title, name, ...fields.map(f => f.code + ' ' + f.description)].join(' ').toLowerCase() }
  })
  return { title: heading!.trim().replace(/^\d+ /, ''), tables }
})
