// The first character lets a keyboard scanner claim the scan before it reaches a focused field.
export const scanPrefix = '~ZZERP-'

export function documentScanText(number: string) {
  return scanPrefix + number
}
