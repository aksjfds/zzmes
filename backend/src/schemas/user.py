from typing import Annotated, Literal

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
    account_department: str | None
    position: Literal['administrator', 'supervisor', 'clerk', 'worker']
    permissions: list[str]
    worker_code: str | None


class LoginResponse(UserModel):
    data: UserResponse
    csrfToken: str


class CurrentUserResponse(UserModel):
    data: UserResponse | None
    csrfToken: str | None = None


class MessageResponse(UserModel):
    message: str


class DepartmentAccountCreate(UserModel):
    worker_code: str | None = Field(default=None, min_length=1, max_length=100)
    username: str = Field(min_length=1, max_length=50, pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
    name: str = Field(min_length=1, max_length=100)
    department: str = Field(min_length=1, max_length=50)
    position: Literal['supervisor', 'clerk', 'worker']
    password: str = Field(min_length=8, max_length=100)


class DepartmentAccountUpdate(UserModel):
    worker_code: str | None = Field(default=None, min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=100)
    password: str | None = Field(default=None, min_length=8, max_length=100)
    revision: int = Field(ge=1)


class AccountStateUpdate(UserModel):
    enabled: bool
    revision: int = Field(ge=1)


class AccountPermissionsUpdate(UserModel):
    permissions: list[str] | None = Field(max_length=150)
    workshop_codes: list[Annotated[str, Field(min_length=1, max_length=50)]] | None = Field(default=None, max_length=150)
    operation_node_codes: list[Annotated[str, Field(min_length=1, max_length=50)]] | None = Field(default=None, max_length=150)
    revision: int = Field(ge=1)


class ManagedAccount(UserResponse):
    enabled: bool
    has_password: bool
    revision: int
    uses_default_permissions: bool


class OperationPermission(UserModel):
    code: str
    label: str
    group: str


class BasicPermissionGroup(UserModel):
    label: str
    codes: list[str]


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


class AccountDepartment(UserModel):
    code: str
    name: str
    permissions: list[OperationPermission]
    basic_permission_groups: list[BasicPermissionGroup]
    supervisor: list[str]
    clerk: list[str]
    worker: list[str]
    worker_permissions: list[OperationPermission]
    workshops: list[AccountWorkshop]
    operation_nodes: list[AccountOperationNode]


class InspectionWorkerChoice(UserModel):
    code: str
    name: str
    workshop_code: str


class AccountDirectory(UserModel):
    accounts: list[ManagedAccount]
    departments: list[AccountDepartment]
    inspection_workers: list[InspectionWorkerChoice]
