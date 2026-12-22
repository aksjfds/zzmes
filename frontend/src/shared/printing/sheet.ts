export type Field = [string, string]
export interface PrintSheet {
  title: string
  no: string
  createdAt: string
  heading?: string
  qr?: string
  fields: Field[]
  columns: string[]
  rows: (string | number)[][]
  signatures: string[]
  note?: string
  total?: number
}
