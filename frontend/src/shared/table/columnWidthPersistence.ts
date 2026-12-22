const STORAGE_PREFIX = 'zzmes.tableColumnWidths.'

export function readColumnWidths(tableKey: string): Record<string, number> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(STORAGE_PREFIX + tableKey) ?? '{}')
    if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
    return Object.fromEntries(Object.entries(value).filter((entry): entry is [string, number] =>
      typeof entry[1] === 'number' && Number.isFinite(entry[1]) && entry[1] > 0,
    ))
  } catch {
    return {}
  }
}

export function rememberColumnWidth(tableKey: string, columnKey: string, width: number) {
  if (!Number.isFinite(width) || width <= 0) return
  try {
    const widths = { ...readColumnWidths(tableKey), [columnKey]: width }
    localStorage.setItem(STORAGE_PREFIX + tableKey, JSON.stringify(widths))
  } catch {
    // Storage may be disabled or full. The table keeps the width for the current view.
  }
}
