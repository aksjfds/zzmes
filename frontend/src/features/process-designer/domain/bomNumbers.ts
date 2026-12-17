import type { BomItem } from './types'

export function nextPartNumber(factoryCode: string, items: BomItem[]): string {
  const prefix = factoryCode.trim()
  if (!prefix) return ''
  const start = `${prefix}-`
  let max = 0n
  for (const item of items) {
    const value = item.part_code.trim()
    if (!value.startsWith(start)) continue
    const suffix = value.slice(start.length)
    if (!/^\d+$/.test(suffix)) continue
    const number = BigInt(suffix)
    if (number > max) max = number
  }
  return `${start}${String(max + 1n).padStart(2, '0')}`
}
