import { showActionError } from '@/shared/feedback/actionMessage'
import { ref, type WatchSource } from 'vue'
import { ElMessage } from 'element-plus'
import { getApiErrorDetail, service } from '@/api/request'
import { usePage } from '../api/usePage'
import { useCommand } from '@/api/command'
import type { ProcessSetOption, SetScope } from '@/features/workshop-catalog'

export function stampRemaining(task: Task) {
  if (task.stamp_input_quantity == null) return 0
  return Math.max(0, task.task_quantity - task.stamp_input_quantity - task.stamp_output_quantity)
}

export type Task = {
  upstream: string[]; downstream: string[]
  supports_process_set: boolean
  process_set: { set_version: string; process_names: string[] } | null
  stamp_output_quantity: number
  stamp_input_quantity: number | null
  id: number; plan_type: 'production' | 'stocking'; plan_id: number; plan_no: string; order_no: string | null
  product_code: string; product_name: string; version: string; edition: string
  node_code: string | null; operation_node_code: string; department_code: string; item_code: string; item_name: string
  task_quantity: number; due_date: string | null; process_set_id: number | null
  status: 'published' | 'completed'; frozen: boolean; plan_revision: number
  metrics: {
    assigned_quantity: number; repair_quantity: number; processing_quantity: number; sent_quantity: number
    inspection_received_quantity: number; result_quantity: number; recheck_quantity: number
    passed_quantity: number; repair_result_quantity: number; scrap_quantity: number; lost_quantity: number
    completed_quantity: number
  }
  material_flows: { item_code: string; received_quantity: number; issued_quantity: number; accepted_output_quantity: number }[]
}
export type DispatchMaterial = {
  version: string; edition: string
  row_key: string
  process_names: Record<string, string>
  completed_processes: string[]
  remaining_processes: string[]
  main_targets: InspectionDestination[]
  stamp_returns: { result_no: string; quantity: number }[]
  main_repair_results: string[]
  worker_name: string | null
  id: number; task_id: number; operation_node_code: string
  plan_no: string; product_code: string; product_name: string; item_code: string; item_name: string
  status: Task['status']; frozen: boolean; work_status: string; quality_status: string
  quantity: number; available_quantity: number; selectable: boolean; dispatch_ready: boolean
}
export type ProcessSetOptions = {
  data: ProcessSetOption[]
  requires_process_set: boolean
  process_set_scope: SetScope | null
  process_set_locked: boolean
  process_set_id: number | null
  plan_revision: number
}
export type Execution = {
  inspection_sent: boolean
  repair_mode: null | 'direct' | 'process' | 'main'
  can_repair: boolean
  pay_type: 'piece' | 'time'
  kind: 'assignment' | 'repair'; no: string; task_id: number; operation_node_code: string
  plan_no: string; item_name: string; item_code: string; created_at: string
  worker_name: string; process_name: string; quantity: number
  processing_record_no: string | null; inspection_no: string | null; inspection_result_no: string | null
}
export type InspectionDestination = { inspection_type: 'main' | 'process'; qc_task_id: number; qc_node_code: string; workshop_code: string }
export type Submission = { no: string; quantity: number } & (
  | (Pick<Execution, 'kind' | 'pay_type' | 'processing_record_no'> & { targets: InspectionDestination[] })
  | { kind: 'quality_assignment' }
)
export type Source = {
  stock_in_operation_id: number; item_code: string; progress_id: number
  available_quantity: number; quantity: number
}
export type Sources = { data: Source[]; next_cursor: number | null; converts_components: boolean }
export type ResultCounts = {
  passed_quantity: number; repair_quantity: number; scrap_quantity: number; lost_quantity: number
}
export type Result = ResultCounts & {
  no: string; assignment_no: string | null; repair_no: string | null; actual_work_hours: string | null
  outputs: { result_type: string; ledger_line_id: number; stock_in_operation_id: number; quantity: number }[]
}
export type Inspection = {
  frozen: boolean
  product_code: string; product_name: string; version: string; edition: string; submitted_quantity: number
  item_name: string; item_code: string
  inspector_name: string | null; scrap_quantity: number | null; lost_quantity: number | null
  passed_transferred: boolean; repair_transferred: boolean; scrap_transferred: boolean
  no: string; assignment_no: string | null; repair_no: string | null; is_reinspection: boolean; inspection_workshop_code: string
  qc_node_code: string; inspection_type: 'main' | 'process'; quantity: number; received_at: string | null
  quality_assignment_no: string | null; inspection_result_no: string | null
  passed_quantity: number | null; repair_quantity: number | null
}
type Mutation = { data: { record_no: string; record_kind: string; quantity: number } }
export type DocumentPage<T> = { data: T[]; total: number | null; next_before_no: string | null }
export async function read<T>(url: string, params: object, signal?: AbortSignal) {
  return (await service.get<T>(url, { params, signal })).data
}
export function errorText(error: unknown) {
  return getApiErrorDetail(error)?.message || '数据加载失败，请刷新重试'
}

export function useDocuments<T>(url: () => string, params: () => object, filter: WatchSource) {
  return usePage<T>((before_no, page_number) => read<DocumentPage<T>>(url(), { ...params(), before_no, page_number }), [filter])
}

export function useWorkshopAction() {
  const submit = useCommand()
  const saving = ref(false)
  const error = ref('')
  async function save(url: string, success: string, body: object, params?: object) {
    if (saving.value) return
    saving.value = true
    error.value = ''
    try {
      const { data } = await submit<Mutation>('post', url, body, params)
      ElMessage.success(`${data.quantity} 件 · ${success}`)
      return data
    } catch (cause) {
      error.value = showActionError(cause, '提交失败，请刷新核对结果')
    } finally {
      saving.value = false
    }
  }
  return { saving, error, save }
}
