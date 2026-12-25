"""System directory changes keep historical actor IDs and invalidate sessions."""

from domain.permissions import DEPARTMENT_NAMES, MANAGEMENT_ROLES
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from database import SessionLocal
from modules.engineering.node_api import operation_nodes
from modules.errors import DomainError
from modules.identity.authentication import hash_password, serialize_user
from modules.identity.permissions import (
    account_department,
    department_permissions,
)
from modules.identity.persistence import DepartmentPermission, PermissionLog, User, UserPermission, UserScope
from modules.identity.repository import access_columns, account_access, delete_user_sessions, nodes
from modules.organization.read_api import workshop_choices

# 外购入库由仓库部办理，外购部仅保留在生产组织中。
ACCOUNT_DEPARTMENTS = {code: name for code, name in DEPARTMENT_NAMES.items() if code != 'purchase'}


def managed_account(user, workshops, targets, grants, scopes):
    return serialize_user(user, workshops, targets, grants, scopes) | {
        'enabled': user.enabled, 'has_password': user.password_hash is not None,
        'revision': user.revision, 'uses_default_permissions': user.uses_default_permissions,
        'scopes': sorted(scopes or [], key=lambda row: (row['scope_type'], row['scope_code'])),
    }


def _catalogues(session, department=None):
    query = select(DepartmentPermission)
    if department:
        query = query.where(DepartmentPermission.department_code == department)
    result = {}
    for row in session.scalars(query):
        result.setdefault(row.department_code, {})[row.permission_code] = row
    return result


def account_directory(warehouse_choices=None):
    with SessionLocal() as session:
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        users = session.execute(select(User, *access_columns())
            .where(User.deleted_at.is_(None)).order_by(User.id)).all()
        workshops = workshop_choices(session, enabled_only=True)
        targets = list(operation_nodes(session).values())
        catalogues = _catalogues(session)
        departments = []
        for code, name in ACCOUNT_DEPARTMENTS.items():
            grants = catalogues.get(code, {})
            ordered = [grants[key] for key in department_permissions(code) if key in grants]
            departments.append({
                'code': code,
                'name': name,
                'permissions': [dict(code=row.permission_code, label=row.label, group=row.group_name)
                                for row in ordered],
                'supervisor': [row.permission_code for row in ordered if row.supervisor_default],
                'clerk': [row.permission_code for row in ordered if row.clerk_default],
                'warehouses': warehouse_choices(session) if code == 'warehouse' and warehouse_choices else [],
                'workshops': [shop for shop in workshops if shop['department_code'] == code],
                'operation_nodes': [target for target in targets if target['department_code'] == code],
            })
        logs = session.execute(select(*PermissionLog.__table__.c).order_by(PermissionLog.id.desc()).limit(100))
        return {
            'accounts': [managed_account(*row) for row in users],
            'departments': departments,
            'permission_logs': [dict(row) for row in logs.mappings()],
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


def _flush_user(session):
    try:
        session.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, 'diag', None), 'constraint_name', None)
        if constraint == 'uq_users_coalesce_department_code_role_active':
            raise DomainError('account_active_supervisor', '该管理范围已有主管，请先停用原主管', status_code=409) from exc
        if constraint == 'uq_users_username':
            raise DomainError('account_username_used', '该用户名已被使用', status_code=409) from exc
        raise


def save_account(session, user):
    _flush_user(session)
    return managed_account(user, *account_access(session, user))


def _scope_rows(session, user, scopes, warehouse_choices):
    department = user.department_code
    selected = {(item.scope_type, item.scope_code) for item in scopes}
    if not department:
        if selected:
            raise DomainError('account_scope_role', '该部门无需分配生产范围')
        return []
    if not selected:
        raise DomainError('account_scope_required', '请至少选择一个数据范围')
    if ('department', department) in selected:
        if len(selected) > 1:
            raise DomainError('account_scope_conflict', '选择全部门时无需勾选其他范围')
    else:
        if department == 'warehouse':
            valid = {('warehouse', row['code']) for row in warehouse_choices(session)}
        else:
            valid = {('operation', code) for code, row in operation_nodes(session, lock=True).items()
                     if row['department_code'] == department}
            valid.update(('workshop', shop['code']) for shop in workshop_choices(
                session, department_code=department, enabled_only=True))
        if not selected <= valid:
            raise DomainError('account_scope_invalid', '请选择本部门的有效范围')
    return [UserScope(user_id=user.id, scope_type=kind, scope_code=code) for kind, code in sorted(selected)]


def _check_supervisor(session, user):
    if user.department_code != 'polishing' or user.position != 'supervisor' or not user.enabled:
        return
    # Serialize changes across both surface-treatment supervisors, including activation.
    session.execute(select(func.pg_advisory_xact_lock(732061, 1)))
    mine = select(nodes.c.operation_node_code).where(nodes.c.user_id == user.id)
    overlap = session.scalar(select(User.id).join(nodes, nodes.c.user_id == User.id).where(
        User.id != user.id, User.enabled.is_(True), User.position == 'supervisor',
        User.department_code == user.department_code, nodes.c.operation_node_code.in_(mine),
    ).limit(1))
    if overlap is not None:
        raise DomainError('account_active_supervisor', '所选工序已有主管，请调整管理范围', status_code=409)


def _apply_grants(session, user, requested, scopes, operator_id, warehouse_choices, before=None):
    department = account_department(user)
    catalogue = _catalogues(session, department).get(department, {})
    allowed = set(catalogue).intersection(department_permissions(department))
    if requested is None:
        codes = {code for code in allowed if (catalogue[code].supervisor_default
                 if user.position == 'supervisor' else catalogue[code].clerk_default)}
    else:
        codes = set(requested)
        if not codes <= allowed:
            raise DomainError('account_permission_scope', '权限超出该部门的操作范围')
    user.uses_default_permissions = requested is None
    if scopes is not None:
        rows = _scope_rows(session, user, scopes, warehouse_choices)
        session.execute(delete(UserScope).where(UserScope.user_id == user.id))
        session.add_all(rows)
    session.execute(delete(UserPermission).where(UserPermission.user_id == user.id))
    session.add_all(UserPermission(user_id=user.id, permission_code=code) for code in sorted(codes))
    if before is not None:
        user.revision += 1
        delete_user_sessions(session, user.id)
    saved = save_account(session, user)
    if user.department_code and saved['operation_node_codes'] == []:
        raise DomainError('account_scope_missing', '所选范围没有可用工序，请重新选择')
    _check_supervisor(session, user)
    session.add(PermissionLog(user_id=user.id, operator_id=operator_id,
        before_state={key: before[key] if before else [] for key in ('permissions', 'scopes')},
        after_state={key: saved[key] for key in ('permissions', 'scopes')}))
    return saved


def create_account(payload, operator_id, warehouse_choices):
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
        session.add(user)
        _flush_user(session)
        return _apply_grants(session, user, None, payload.scopes, operator_id, warehouse_choices)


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
        saved = change_account(session, user)
        _check_supervisor(session, user)
        return saved


def update_account_permissions(account_id, payload, operator_id, warehouse_choices):
    with SessionLocal.begin() as session:
        user = locked_account(session, account_id, payload.revision)
        department = account_department(user)
        if user.is_system or department is None:
            raise DomainError('account_permission_scope', '系统管理员不参与部门业务授权')
        before = managed_account(user, *account_access(session, user))
        return _apply_grants(session, user, payload.permissions, payload.scopes, operator_id, warehouse_choices, before)


def change_account_details(session, user, payload):
    if payload.password is not None:
        if user.is_system and len(payload.password) < 12:
            raise DomainError("account_admin_password", "系统管理员密码至少需要12个字符")
        user.password_hash = hash_password(payload.password)
    if payload.password is None:
        user.revision += 1
        return save_account(session, user)
    return change_account(session, user)
