"""System directory changes keep historical actor IDs and invalidate sessions."""

from domain.permissions import DEPARTMENT_NAMES, MANAGEMENT_ROLES
from domain.production_scope import requires_production_scope
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from modules.engineering.node_api import operation_nodes
from modules.errors import DomainError
from modules.identity.authentication import hash_password, serialize_user
from modules.identity.permissions import (
    account_department,
    assignable_permissions,
    defaults,
    department_permissions,
)
from modules.identity.persistence import User
from modules.identity.repository import (
    account_operation_codes,
    account_workshop_codes,
    delete_user_sessions,
    operation_codes_projection,
    workshop_codes_projection,
)
from modules.organization.read_api import workshop_choices

# 外购入库由仓库部办理，外购部仅保留在生产组织中。
ACCOUNT_DEPARTMENTS = {code: name for code, name in DEPARTMENT_NAMES.items() if code != 'purchase'}


def managed_account(user, workshops, targets):
    return serialize_user(user, workshops, targets) | {'enabled': user.enabled, 'has_password': user.password_hash is not None,
        'revision': user.revision, 'uses_default_permissions': user.permissions is None}


def account_directory():
    with SessionLocal() as session:
        users = session.execute(select(User, workshop_codes_projection(), operation_codes_projection())
            .where(User.deleted_at.is_(None)).order_by(User.id)).all()
        workshops = workshop_choices(session)
        targets = list(operation_nodes(session).values())
        departments = []
        for code, name in ACCOUNT_DEPARTMENTS.items():
            catalogue = department_permissions(code)
            clerk_permissions = assignable_permissions(code, 'clerk')
            departments.append({
                'code': code,
                'name': name,
                'permissions': [dict(item, supervisor_only=key not in clerk_permissions)
                                for key, item in catalogue.items()],
                'supervisor': defaults(code, 'supervisor'),
                'supervisor_scoped': requires_production_scope(code, 'supervisor'),
                'clerk': defaults(code, 'clerk'),
                'workshops': [shop for shop in workshops if shop['department_code'] == code],
                'operation_nodes': [target for target in targets if target['department_code'] == code],
            })
        return {
            'accounts': [managed_account(user, codes, targets) for user, codes, targets in users],
            'departments': departments,
        }


def department_login_options():
    accounts_by_department: dict[str, list[dict[str, str]]] = {code: [] for code in ACCOUNT_DEPARTMENTS}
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
    return [{'code': code, 'name': name, 'accounts': accounts_by_department[code]}
            for code, name in ACCOUNT_DEPARTMENTS.items()]


def save_account(session, user):
    try:
        session.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, 'diag', None), 'constraint_name', None)
        if constraint == 'uq_users_coalesce_department_code_role_active':
            raise DomainError('account_active_supervisor', '该管理范围已有主管，请先停用原主管', status_code=409) from exc
        if constraint == 'uq_users_username':
            raise DomainError('account_username_used', '该用户名已被使用', status_code=409) from exc
        raise
    return managed_account(user, account_workshop_codes(session, user), account_operation_codes(session, user))


def assign_production_scope(session, user, node_code):
    if not requires_production_scope(user.department_code, user.position):
        if node_code is not None:
            raise DomainError('account_scope_role', '该岗位无需选择管理范围')
        return
    node = operation_nodes(session, lock=True).get(node_code)
    if not node or node['department_code'] != user.department_code:
        raise DomainError('account_scope_invalid', '请选择本部门的有效工序范围')
    if user.position == 'supervisor' and not (node['group_code'] or node['workshop_code']):
        raise DomainError('account_scope_invalid', '请选择车间组或车间')
    user.clerk_group_code = node['group_code']
    user.clerk_workshop_code = node['workshop_code']
    user.clerk_scope = 'group' if node['group_code'] else 'workshop' if node['workshop_code'] else 'department'


def create_account(payload):
    if payload.department not in ACCOUNT_DEPARTMENTS or payload.position not in {'supervisor', 'clerk'}:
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
        assign_production_scope(session, user, payload.scope_node_code)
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
        if payload.permissions is None:
            user.permissions = None
        else:
            allowed = assignable_permissions(department, user.position)
            if set(payload.permissions) - allowed:
                raise DomainError('account_permission_scope', '权限超出该部门或岗位的操作范围')
            user.permissions = ','.join(dict.fromkeys(payload.permissions))
        if payload.scope_node_code is not None:
            assign_production_scope(session, user, payload.scope_node_code)
        return change_account(session, user)


def change_account_details(session, user, payload):
    if payload.password is not None:
        if user.is_system and len(payload.password) < 12:
            raise DomainError("account_admin_password", "系统管理员密码至少需要12个字符")
        user.password_hash = hash_password(payload.password)
    if payload.password is None:
        user.revision += 1
        return save_account(session, user)
    return change_account(session, user)
