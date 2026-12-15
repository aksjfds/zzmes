"""System directory changes keep historical actor IDs and invalidate sessions."""

from domain.permissions import DEPARTMENT_NAMES, MANAGEMENT_ROLES
from domain.production_operations import QC_NODES
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from modules.engineering.node_api import operation_nodes, require_inspection_worker
from modules.errors import DomainError
from modules.identity.authentication import hash_password, serialize_user
from modules.identity.permissions import (
    account_department,
    basic_permission_groups,
    defaults,
    department_permissions,
)
from modules.identity.persistence import User
from modules.identity.repository import (
    account_operation_codes,
    account_workshop_codes,
    delete_user_sessions,
    operation_codes_projection,
    replace_operation_codes,
    replace_workshop_codes,
    workshop_codes_projection,
)
from modules.organization.planning_catalog import (
    inspection_worker_choices,
    worker_reference,
)
from modules.organization.read_api import workshop_choices


def managed_account(user, workshops, targets):
    return serialize_user(user, workshops, targets) | {'enabled': user.enabled, 'has_password': user.password_hash is not None,
        'revision': user.revision, 'uses_default_permissions': user.permissions is None}


def account_directory():
    with SessionLocal() as session:
        users = session.execute(select(User, workshop_codes_projection(), operation_codes_projection())
            .where(User.deleted_at.is_(None)).order_by(User.id)).all()
        workshops = workshop_choices(session)
        targets = list(operation_nodes(session).values())
        inspection_workshops = {node['workshop_code'] for node in targets if node['code'] in QC_NODES}
        inspection_workers = [worker for worker in inspection_worker_choices(session)
                              if worker['workshop_code'] in inspection_workshops]
        departments = []
        for code, name in DEPARTMENT_NAMES.items():
            catalogue = department_permissions(code)
            departments.append({
                'code': code,
                'name': name,
                'permissions': list(catalogue.values()),
                'basic_permission_groups': basic_permission_groups(code, catalogue),
                'supervisor': defaults(code, 'supervisor'),
                'clerk': defaults(code, 'clerk'),
                'worker': defaults(code, 'worker'),
                'worker_permissions': list(department_permissions(code, position='worker').values()),
                'workshops': [shop for shop in workshops if shop['department_code'] == code],
                'operation_nodes': [target for target in targets if target['department_code'] == code],
            })
        return {
            'accounts': [managed_account(user, codes, targets) for user, codes, targets in users],
            'departments': departments,
            'inspection_workers': inspection_workers,
        }


def department_login_options():
    accounts_by_department: dict[str, list[dict[str, str]]] = {code: [] for code in DEPARTMENT_NAMES}
    with SessionLocal() as session:
        accounts = session.execute(
            select(User.username, User.display_name, User.role, User.department_code)
            .where(
                User.enabled.is_(True),
                User.deleted_at.is_(None),
                User.is_system.is_(False),
                User.password_hash.is_not(None),
            )
            .order_by((User.position == 'supervisor').desc(), User.id)
        )
        for account in accounts:
            department = account_department(account)
            if department is not None and department in accounts_by_department:
                accounts_by_department[department].append({'username': account.username, 'name': account.display_name})
    return [{'code': code, 'name': name, 'accounts': accounts_by_department[code]} for code, name in DEPARTMENT_NAMES.items()]


def save_account(session, user):
    try:
        session.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, 'diag', None), 'constraint_name', None)
        if constraint == 'uq_users_coalesce_department_code_role_active':
            raise DomainError('account_active_supervisor', '该部门已有启用的主管账户，请先停用原主管', status_code=409) from exc
        if constraint == 'uq_users_username':
            raise DomainError('account_username_used', '该用户名已被使用', status_code=409) from exc
        raise
    return managed_account(user, account_workshop_codes(session, user), account_operation_codes(session, user))


def create_account(payload):
    if payload.department not in DEPARTMENT_NAMES or payload.position not in {'supervisor', 'clerk', 'worker'}:
        raise DomainError('account_department', '请选择有效的部门和岗位')
    role = MANAGEMENT_ROLES.get(payload.department, 'production')
    with SessionLocal.begin() as session:
        user = User(
            username=payload.username,
            display_name=payload.name,
            password_hash=hash_password(payload.password),
            role=role,
            department_code=payload.department if role == 'production' else None,
            position=payload.position,
            enabled=True,
        )
        bind_inspection_worker(session, user, payload.worker_code)
        session.add(user)
        return save_account(session, user)


def locked_account(session, account_id, revision):
    user = session.scalar(select(User).where(User.id == account_id, User.deleted_at.is_(None)).with_for_update())
    if user is None:
        raise DomainError('account_missing', '账户不存在', status_code=404)
    if user.revision != revision:
        raise DomainError('account_changed', '账户已更新，请刷新后重试', status_code=409)
    return user


def change_account(session, user):
    user.revision += 1
    delete_user_sessions(session, user.id)
    return save_account(session, user)


def update_account(account_id, payload):
    with SessionLocal.begin() as session:
        user = locked_account(session, account_id, payload.revision)
        user.display_name = payload.name
        if 'worker_code' in payload.model_fields_set:
            bind_inspection_worker(session, user, payload.worker_code)
        return change_account_details(session, user, payload)


def update_account_state(account_id, revision, enabled):
    with SessionLocal.begin() as session:
        user = locked_account(session, account_id, revision)
        if user.is_system:
            raise DomainError('account_system_required', '系统管理员账户不能停用')
        user.enabled = enabled
        return change_account(session, user)


def update_account_permissions(account_id, payload):
    with SessionLocal.begin() as session:
        user = locked_account(session, account_id, payload.revision)
        department = account_department(user)
        if user.is_system or department is None:
            raise DomainError('account_permission_scope', '系统管理员不参与部门业务授权')
        if user.position == 'worker':
            if payload.workshop_codes is not None or payload.operation_node_codes is not None:
                raise DomainError('inspection_worker_grants', '质检工人不能分配文员节点或车间权限')
            if payload.permissions is not None and set(payload.permissions) - {'qc:inspect', 'qc:reinspect'}:
                raise DomainError('inspection_worker_grants', '质检工人只能登记本人检验结果')
        if (user.position != 'worker' and payload.permissions is not None
                and set(payload.permissions) & {'qc:inspect', 'qc:reinspect'}):
            raise DomainError('inspection_result_worker_only', 'QC结果登记权限只适用于质检工人账户')
        if payload.permissions is None:
            user.permissions = None
        else:
            allowed = department_permissions(department, position=user.position)
            if set(payload.permissions) - allowed.keys():
                raise DomainError('account_permission_scope', '权限超出该部门的操作范围')
            user.permissions = ','.join(dict.fromkeys(payload.permissions))
        if payload.workshop_codes is not None:
            if user.department_code is None or user.position != 'clerk':
                raise DomainError('account_workshop_role', '仅生产文员可分配车间权限')
            codes = set(payload.workshop_codes)
            choices = workshop_choices(session, department_code=user.department_code, codes=codes)
            if {shop['code'] for shop in choices} != codes:
                raise DomainError('account_workshop_scope', '车间必须属于此文员所在部门')
            replace_workshop_codes(session, user, codes)
        if payload.operation_node_codes is not None:
            if user.department_code is None or user.position != 'clerk':
                raise DomainError('account_target_role', '仅生产文员可分配节点权限')
            codes = set(payload.operation_node_codes)
            allowed = {code for code, target in operation_nodes(session).items() if target['department_code'] == user.department_code}
            if codes - allowed:
                raise DomainError('account_target_scope', '节点必须属于此文员所在部门')
            replace_operation_codes(session, user, codes)
        return change_account(session, user)


def bind_inspection_worker(session, user, worker_code):
    if user.position != "worker":
        if worker_code is not None:
            raise DomainError("account_worker_role", "只有质检工人账户可以绑定工人", path="worker_code")
        return
    if user.department_code != "qc" or worker_code is None:
        raise DomainError("account_worker_required", "质检工人账户须属于品质部并绑定工人", path="worker_code")
    worker = worker_reference(session, worker_code, lock=True)
    require_inspection_worker(session, worker)
    user.worker_code = worker_code


def change_account_details(session, user, payload):
    if payload.password is not None:
        if user.is_system and len(payload.password) < 12:
            raise DomainError("account_admin_password", "系统管理员密码至少需要12个字符")
        user.password_hash = hash_password(payload.password)
    if payload.password is None and "worker_code" not in payload.model_fields_set:
        user.revision += 1
        return save_account(session, user)
    return change_account(session, user)
