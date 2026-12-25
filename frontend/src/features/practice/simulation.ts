import { createPracticeApi } from '@/shared/api/practice'
import type { Lesson } from './model'

type Values = (string | number | undefined)[]
type Receipt = { summary: string; details: Record<string, string | number> }

// 练习只在本轮保留结果。再次开始会创建全新会话。
export function exerciseSession(lesson: Lesson) {
  let receipt: Receipt | undefined
  const api = createPracticeApi({}, {
    'post /exercise': body => {
      if (receipt) return receipt
      const values = body as Values
      if (lesson.fields.some((f,i) => f.value !== values[i])) throw new Error('请核对练习内容')
      const details: Receipt['details'] = {}
      lesson.fields.forEach((f,i) => { details[f.label] = values[i]! })
      const paper = lesson.paper
      if (lesson.effect === 'bom') {
        const qty = Number(details.装配体数量)
        Object.assign(details, { 主体投入: qty, 过桥投入: qty * 2, 可派工: Number(lesson.record.可派工) - qty })
      } else if (lesson.effect === 'assign') {
        details.可派工 = Number(lesson.record.可派工) - Number(details.派工数量)
      } else if (lesson.effect === 'ship') {
        const qty = Number(lesson.record.应出库)
        Object.assign(details, { 已发货: qty, 库存扣减: qty, 状态: '已出库' })
      } else if (lesson.effect === 'print') {
        Object.assign(details, lesson.record)
      } else if (paper && lesson.incoming) {
        if (lesson.action === '取消') Object.assign(details, { 状态: '已取消', 退回: paper.count })
        else {
          const n = Number(details.实收数量 ?? 0) + Number(details.合格实收 ?? 0) + Number(details.返修实收 ?? 0)
          Object.assign(details, { 状态: '已接收', 遗失: paper.count - n, 在单: 0 })
        }
      } else if (paper?.kind === 'sale') {
        Object.assign(details, { 本次划拨: Number(details['B01 出库数']) + Number(details['B02 出库数']), 状态: '待出库' })
      } else if (paper) {
        Object.assign(details, { 状态: '待接收', 在单: paper.count, 接收: paper.to })
      }
      receipt = { summary: lesson.outcome, details }
      return receipt
    },
  })
  return (values: Values) => api.submit<Receipt>('post','/exercise',values)
}
