export type Cell = string | number | [string] | [string, string]
export interface SampleRow {
  cells: Cell[]
  detail?: Sample
}

export interface Sample {
  key: string
  title: string
  columns: string[]
  rows: SampleRow[]
  dialog: boolean
}

export function table(title: string, columns: string, rows: Cell[][], details?: (Sample | undefined)[], key = title): Sample {
  const labels = columns.split('|')
  if (rows.some(row => row.length !== labels.length)) throw new Error(title + '样例与列数不符')
  return {
    key, title, columns: labels, dialog: false,
    rows: rows.map((cells, index) => ({ cells, detail: details?.[index] })),
  }
}

export function dialog(title: string, columns: string, rows: Cell[][]): Sample {
  return { ...table(title, columns, rows), dialog: true }
}

export const product: Cell = ['Z8739-B01', '手袋扣']
export const body: Cell = ['主体', 'Z8739-01']
export const pin: Cell = ['插销', 'Z8739-02']
export const plan = 'P-TEST-001'
export const order = 'SO-TEST-001'
export const time = '2026-12-14 09:30'
export const date = '2026-12-14'
export const due = '2026-12-25'
export const identity = '厂编|物料'
export const orderColumns = '客户单号|客户|订单日期|交货日期|状态'
