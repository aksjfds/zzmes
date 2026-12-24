export const dialogWidths = { xs: 420, sm: 520, md: 720, complex: 760, lg: 960, xl: 1200 } as const

export interface DialogProps {
  modelValue?: boolean
  title?: string
  size?: keyof typeof dialogWidths
  busy?: boolean
  cancelText?: string
}

export interface FormProps extends DialogProps {
  preview?: () => import('../printing/sheet').PrintSheet | false
  validate?: () => boolean | Promise<boolean>
  submit?: () => unknown
  submitText?: string
  successMessage?: string
  disabled?: boolean
}

export interface ConfirmOptions {
  title: string
  message: string
  description?: string
  type?: 'info' | 'warning' | 'danger'
  confirmText?: string
  cancelText?: string
  successMessage?: string
  submit?: () => unknown
}
