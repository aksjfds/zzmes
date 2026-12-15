import hashlib
import secrets

from modules.engineering.node_api import require_inspection_worker
from modules.identity.permissions import account_department, account_permissions
from modules.identity.persistence import User
from modules.identity.repository import find_user_for_login
from modules.organization.planning_catalog import worker_reference


def _digest(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=32768, r=8, p=1, maxmem=64 * 1024 * 1024).hex()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f'scrypt${salt.hex()}${_digest(password, salt)}'


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, salt, digest = encoded.split('$')
        return algorithm == 'scrypt' and secrets.compare_digest(_digest(password, bytes.fromhex(salt)), digest)
    except ValueError:
        return False


def serialize_user(user: User, workshop_codes: list[str] | None, operation_node_codes: list[str] | None) -> dict:
    is_production_clerk = user.department_code is not None and user.position == 'clerk'
    return {
        "id": user.id,
        "username": user.username,
        "name": user.display_name,
        "is_system": user.is_system,
        "role": user.role,
        "department_code": user.department_code,
        "workshop_codes": sorted(workshop_codes or ()) if is_production_clerk else None,
        "operation_node_codes": sorted(operation_node_codes or ()) if is_production_clerk else None,
        "account_department": account_department(user),
        "position": user.position,
        "worker_code": user.worker_code,
        "permissions": account_permissions(user),
    }


def authenticate_user(session, username: str, password: str) -> User:
    user = find_user_for_login(session, username)
    if user is not None and user.password_hash is not None and verify_password(password, user.password_hash):
        if user.position == 'worker':
            require_inspection_worker(session, worker_reference(session, user.worker_code, lock=True))
        return user
    raise ValueError('用户名或密码错误，或账号尚未设置密码')
