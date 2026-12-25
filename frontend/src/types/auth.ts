export type UserProfile = {
  id: number
  username: string
  name: string
  is_system: boolean
  role: string
  department_code: string | null
  workshop_codes: string[] | null
  warehouse_codes?: string[] | null
  operation_node_codes: string[] | null
  account_department: string | null
  position: 'administrator' | 'supervisor' | 'clerk'
  permissions: string[]
}

export type LoginPayload = {
  username: string
  password: string
}

export type LoginDepartmentOption = {
  code: string
  name: string
  accounts: { username: string; name: string }[]
}
