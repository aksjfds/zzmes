import type { ProcessFlow } from './types'

export function processRouteNumbers(flow: ProcessFlow): ReadonlyMap<string, number> {
  const numbers = new Map<string, number>()
  const nextNodes = new Map(flow.nodes.map(node => [node.id, [] as string[]]))
  for (const edge of flow.edges) {
    if (nextNodes.has(edge.target_node_id)) nextNodes.get(edge.source_node_id)?.push(edge.target_node_id)
  }

  const queue: string[] = []
  for (const node of flow.nodes) {
    if (node.type === 'part' || node.department_code === 'OP-ASSEMBLY' || node.department_code === 'OP-LASER') {
      numbers.set(node.id, 0)
      queue.push(node.id)
    }
  }

  // Traverse from all starts together so a merge uses the nearest start, including in cycles.
  for (const nodeId of queue) {
    const number = numbers.get(nodeId)!
    for (const nextId of nextNodes.get(nodeId)!) {
      if (numbers.has(nextId)) continue
      numbers.set(nextId, number + 1)
      queue.push(nextId)
    }
  }
  return numbers
}
