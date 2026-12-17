import type LogicFlow from '@logicflow/core'
import type { ProductionOperation } from '@/features/production-departments'
import { processFlowDisplayLabel } from '@/shared/process-flow/appearance'
import { inspectionTypes } from '@/shared/process-flow/types'
import { outsourceNodeLabel, outsourceProcessOf, outsourceProcesses } from '@/shared/outsourcing/processes'

export type NodeChoiceKind = 'qc' | 'outsource' | 'warehouse'

export const nodeChoices: Record<NodeChoiceKind, { title: string; options: { value: string; label: string }[] }> = {
  qc: { title: '选择检验类型', options: inspectionTypes.map(value => ({ value, label: value })) },
  outsource: { title: '选择外发工序', options: outsourceProcesses.map(value => ({ value, label: outsourceNodeLabel(value) })) },
  warehouse: { title: '选择入库类型', options: [{ value: 'warehouse', label: '物料入库' }, { value: 'finished', label: '成品入库' }] },
}

export function currentNodeChoice(code: unknown, label: string, inspection: unknown) {
  if (code === 'warehouse' || code === 'finished') return { kind: 'warehouse' as const, value: code }
  if (code === 'qc') return { kind: 'qc' as const, value: inspectionTypes.find(type => type === inspection) }
  if (code === 'outsource') return { kind: 'outsource' as const, value: outsourceProcessOf(label) }
}

export function processDepartmentNodeConfig(department: ProductionOperation): LogicFlow.NodeConfig {
  return {
    type: 'department', x: 0, y: 0, text: processDepartmentLabel(department), properties: {
      departmentCode: department.code,
    },
  }
}

export function processDepartmentLabel(department: ProductionOperation) {
  return processFlowDisplayLabel(department.name, undefined, department.code)
}
