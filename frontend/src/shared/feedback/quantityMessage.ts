export function quantityIssue(label: string, value: number | null | undefined, minimum: 0 | 1 = 1, maximum?: number) {
  if (value == null) return `请填写${label}`
  if (Math.abs(value) > Number.MAX_SAFE_INTEGER) return `${label}超出系统可处理范围，请核对数量`
  if (!Number.isSafeInteger(value) || value < minimum) {
    return `${label}须为${minimum ? '正整数' : '零或正整数'}`
  }
  if (maximum != null && value > maximum) return `${label}不能超过 ${maximum} 件`
  return ''
}

export function totalIssue(label: string, expected: number, actual: number) {
  const difference = expected - actual
  if (!difference) return ''
  return `${label} ${expected} 件，已填 ${actual} 件，${difference > 0 ? '还差' : '多出'} ${Math.abs(difference)} 件`
}
