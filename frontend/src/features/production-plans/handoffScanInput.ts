import { scanPrefix } from '@/shared/printing/documentScanText'

export function scanNumber(value: string) {
  const text = value.trim().toUpperCase()
  if (text.startsWith(scanPrefix)) return text.slice(scanPrefix.length)
  const match = text.match(/(?:^|[\r\n])(?:单号[：:]\s*|MATERIAL_MOVE:|INSPECTION:)?((?:I|PICK|MOVE|RETURN|PASS|REPAIR|IN|SCRAP)-L-\d+)(?:[\r\n]|$)/)
  return match?.[1]
}

export function listenForHandoffScans(onScan: (number: string) => void) {
  let buffer = ''
  let consumedKey = ''
  const marker = scanPrefix.charAt(0)
  let timer: number | undefined

  function reset() {
    window.clearTimeout(timer)
    buffer = ''
  }

  function finish() {
    const number = scanNumber(buffer)
    reset()
    if (number !== undefined) onScan(number)
    return number !== undefined
  }

  function keydown(event: KeyboardEvent) {
    if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return
    if (event.key === 'Shift') return
    const marked = buffer.startsWith(marker)
    if (event.key === 'Enter' || event.key === 'Tab') {
      if (finish() || marked) {
        consumedKey = event.key
        event.preventDefault()
        event.stopImmediatePropagation()
      }
      return
    }
    if (event.key === marker || (event.code === 'Backquote' && event.shiftKey)) {
      reset()
      buffer = marker
    } else if (marked) {
      // The new QR payload is ASCII even when the workstation has a Chinese IME active.
      const key = event.code.match(/^(?:Key|Digit)([A-Z0-9])$/)?.[1]
        ?? (event.code === 'Minus' ? '-' : event.key)
      if (key.length !== 1) return reset()
      buffer += key
      if (buffer.length <= scanPrefix.length && !scanPrefix.startsWith(buffer.toUpperCase())) return reset()
    } else {
      if (event.key.length !== 1 || event.isComposing
        || (event.target instanceof Element && event.target.closest('input, textarea, [contenteditable]'))) return reset()
      buffer += event.key
    }
    if (buffer.startsWith(marker)) {
      event.preventDefault()
      event.stopImmediatePropagation()
    }
    if (buffer.length > 240) return reset()
    window.clearTimeout(timer)
    timer = window.setTimeout(finish, 180)
  }

  function keyup(event: KeyboardEvent) {
    if (event.key !== consumedKey) return
    consumedKey = ''
    event.preventDefault()
    event.stopImmediatePropagation()
  }

  function paste(event: ClipboardEvent) {
    const text = event.clipboardData?.getData('text/plain')
    if (!text) return
    const number = scanNumber(text)
    if (number === undefined) return
    if (event.target instanceof Element && event.target.closest('input, textarea, [contenteditable]')
      && !text.toUpperCase().startsWith(scanPrefix)) return
    reset()
    event.preventDefault()
    event.stopImmediatePropagation()
    onScan(number)
  }

  const capture = { capture: true }
  window.addEventListener('keydown', keydown, capture)
  window.addEventListener('keyup', keyup, capture)
  window.addEventListener('paste', paste, capture)
  window.addEventListener('blur', reset)
  return () => {
    reset()
    window.removeEventListener('keydown', keydown, capture)
    window.removeEventListener('keyup', keyup, capture)
    window.removeEventListener('paste', paste, capture)
    window.removeEventListener('blur', reset)
  }
}
