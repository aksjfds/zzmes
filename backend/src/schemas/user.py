from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UserModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginPayload(UserModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=100)


class LoginAccountOption(UserModel):
    username: str
    name: str


class LoginDepartmentOption(UserModel):
    code: str
    name: str
    accounts: list[LoginAccountOption]


class UserResponse(UserModel):
    id: int
    username: str
    name: str
    is_system: bool
    role: str
    department_code: str | None
    workshop_codes: list[str] | None
    operation_node_codes: list[str] | None
    warehouse_codes: list[str] | None = None
    account_department: str | None
    position: Literal['administrator', 'supervisor', 'clerk']
    permissions: list[str]


class LoginResponse(UserModel):
    data: UserResponse
    csrfToken: str


class CurrentUserResponse(UserModel):
    data: UserResponse | None
    csrfToken: str | None = None


class MessageResponse(UserModel):
    message: str


class ScopeSelection(UserModel):
    scope_type: Literal['department', 'operation', 'workshop', 'warehouse']
    scope_code: str = Field(min_length=1, max_length=100)


class DepartmentAccountCreate(UserModel):
    scopes: list[ScopeSelection] = Field(default_factory=list, max_length=500)
    username: str = Field(min_length=1, max_length=50, pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
    name: str = Field(min_length=1, max_length=100)
    department: str = Field(min_length=1, max_length=50)
    position: Literal['supervisor', 'clerk']
    password: str = Field(min_length=8, max_length=100)


class DepartmentAccountUpdate(UserModel):
    name: str = Field(min_length=1, max_length=100)
    password: str | None = Field(default=None, min_length=8, max_length=100)
    revision: int = Field(ge=1)


class AccountStateUpdate(UserModel):
    enabled: bool
    revision: int = Field(ge=1)


class AccountPermissionsUpdate(UserModel):
    permissions: list[str] | None = Field(max_length=150)
    scopes: list[ScopeSelection] | None = Field(default=None, max_length=500)
    revision: int = Field(ge=1)


class ManagedAccount(UserResponse):
    enabled: bool
    has_password: bool
    revision: int
    uses_default_permissions: bool
    scopes: list[ScopeSelection]


class OperationPermission(UserModel):
    code: str
    label: str
    group: str


class AccountWorkshop(UserModel):
    code: str
    name: str
    department_code: str
    group_code: str | None


class AccountOperationNode(UserModel):
    code: str
    name: str
    department_code: str
    group_code: str | None
    workshop_code: str | None


class AccountWarehouse(UserModel):
    code: str
    name: str


class GrantState(UserModel):
    scopes: list[ScopeSelection]
    permissions: list[str]


class PermissionChange(UserModel):
    id: int
    user_id: int
    operator_id: int
    created_at: datetime
    before_state: GrantState
    after_state: GrantState


class AccountDepartment(UserModel):
    code: str
    name: str
    permissions: list[OperationPermission]
    supervisor: list[str]
    clerk: list[str]
    warehouses: list[AccountWarehouse]
    workshops: list[AccountWorkshop]
    operation_nodes: list[AccountOperationNode]


class AccountDirectory(UserModel):
    permission_logs: list[PermissionChange]
    accounts: list[ManagedAccount]
    departments: list[AccountDepartment]
