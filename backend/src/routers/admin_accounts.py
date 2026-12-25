from typing import Annotated

from authorization import require_any_permission
from domain.permissions import ADMIN_ACCOUNTS
from fastapi import APIRouter, Depends
from modules.identity.api import (
    account_directory,
    create_account,
    update_account,
    update_account_permissions,
    update_account_state,
)
from modules.planning.api import warehouse_choices
from schemas.user import (
    AccountDirectory,
    AccountPermissionsUpdate,
    AccountStateUpdate,
    DepartmentAccountCreate,
    DepartmentAccountUpdate,
    ManagedAccount,
)

router = APIRouter(prefix='/admin/accounts', tags=['account-admin'])
Administrator = Annotated[dict, Depends(require_any_permission(ADMIN_ACCOUNTS))]
AdministratorWrite = Annotated[dict, Depends(require_any_permission(ADMIN_ACCOUNTS, csrf=True))]


@router.get('', response_model=AccountDirectory)
def directory(_: Administrator):
    return account_directory(warehouse_choices)


@router.post('', status_code=201, response_model=ManagedAccount)
def create(payload: DepartmentAccountCreate, operator: AdministratorWrite):
    return create_account(payload, operator['id'], warehouse_choices)


@router.put('/{account_id}', response_model=ManagedAccount)
def update(account_id: int, payload: DepartmentAccountUpdate, _: AdministratorWrite):
    return update_account(account_id, payload)


@router.put('/{account_id}/state', response_model=ManagedAccount)
def state(account_id: int, payload: AccountStateUpdate, _: AdministratorWrite):
    return update_account_state(account_id, payload.revision, payload.enabled)


@router.put('/{account_id}/permissions', response_model=ManagedAccount)
def permissions(account_id: int, payload: AccountPermissionsUpdate, operator: AdministratorWrite):
    return update_account_permissions(account_id, payload, operator['id'], warehouse_choices)
