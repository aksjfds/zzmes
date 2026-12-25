import type { UserProfile } from '@/shared/types/auth'

export type Kind = 'inspection' | 'return_transfer' | 'operation_transfer' | 'requisition' | 'warehouse_in' | 'scrap_in' | 'sale'
export type Paper = { kind: Kind; from: string; to: string; count: number; repair?: number }
export type Field = {
  label: string
  value: string | number
  choices?: string[]
  widget?: 'stock' | 'route' | 'graph' | 'date'
  help?: string
}
export type Lesson = {
  id: string
  title: string
  tab: string
  action: string
  fields: Field[]
  record: Record<string, string | number>
  outcome: string
  confirm?: string
  paper?: Paper
  incoming?: boolean
  expanded?: boolean
  header?: boolean
  effect?: 'bom' | 'assign' | 'ship' | 'print'
}
export type Add = (permission: string, lesson: Omit<Lesson, 'id'>, requires?: string[]) => void
export type Context = { add: Add; user: UserProfile; op: string; dept: string }
export const input = (label: string, value: string | number, help?: string): Field => ({ label, value, help })
export const pick = (label: string, value: string, ...others: string[]): Field =>
  ({ label, value, choices: [...others, value] })
export const count = (n = 50) => input('数量', n)
export const product = 'Z8739-B01'
export const material = 'Z8739-01 · 主体'
export const stock = { 厂编: product, 物料: material }
export const work = { 计划号: 'P-001', ...stock }
export const task = { ...work, 任务数: 100 }
export const qc = () => pick('质检工序', '线检', 'FQC')
export const results = [input('合格数量', 45), input('返修数量', 3), input('报废数量', 2)]
