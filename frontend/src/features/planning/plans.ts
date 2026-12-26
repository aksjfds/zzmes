import { service } from '@/shared/api/request'
import { useCommand } from '@/shared/api/command'
import type { ProductVersionKey } from '@/features/engineering'
import type { PlanAction, PlanKind, PlanStatus, PreparationOptions, ProductionPlan, PlanItemInput } from './types'

export type OrderPlanLink = ProductVersionKey & {
  quantity: number
  frozen: boolean
  order_no: string
  order_item_id: number
  plan_no: string
  source_plan_no?: string | null
  item_id: number
  status: PlanStatus
}

export async function queryOrderPlanLinks(order_nos: string[], signal: AbortSignal) {
  return (await service.get<{ data: OrderPlanLink[] }>('/production-plans/order-plan-links', {
    params: { order_nos }, paramsSerializer: { indexes: null }, signal,
  })).data.data
}

export async function queryPreparationParts({ product_code, finishing_code, version }: ProductVersionKey, part_code: string) {
  return (await service.get<PreparationOptions>('/stocking-plans/preparation-options', {
    params: { product_code, finishing_code, version, part_code },
  })).data
}

function path(kind: PlanKind) {
  return kind === 'production' ? '/production-plans' : '/stocking-plans'
}

export async function queryPlans(kind: PlanKind, keyword: string, state?: PlanStatus, before_no?: string | number, page_number?: number) {
  return (await service.get<{ data: ProductionPlan[]; total: number | null; next_before_no: string | null }>(path(kind), {
    params: { keyword, state, before_no, page_number },
  })).data
}

export async function queryPlan(kind: PlanKind, plan_no: string, dialogSignal?: AbortSignal) {
  return (await service.get<{ data: ProductionPlan }>(path(kind) + '/detail', {
    params: { plan_no }, dialogLookup: !!dialogSignal, signal: dialogSignal,
  })).data.data
}

export function usePlanCommands() {
  const submit = useCommand()
  return {
    save(kind: PlanKind, data: { no: string; note: string; items: PlanItemInput[]; order_no?: string; source_plan_no?: string }, plan?: ProductionPlan) {
      if (!plan) return submit('post', path(kind), data)
      return submit('put', path(kind) + '/detail', {
        items: data.items, note: data.note, expected_revision: plan.revision,
      }, { plan_no: plan.no })
    },
    changeState(plan: ProductionPlan, action: PlanAction) {
      return submit('post', path(plan.kind) + '/actions', {
        expected_revision: plan.revision, action,
      }, { plan_no: plan.no })
    },
    freeze(plan: ProductionPlan, item_id: number, frozen: boolean) {
      return submit('put', '/production-plans/freeze', { expected_revision: plan.revision, frozen },
        { plan_no: plan.no, item_id })
    },
  }
}
