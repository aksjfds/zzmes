from sqlalchemy import select

from modules.errors import DomainError
from modules.identity.persistence import User


def usernames_by_ids(session, user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    return dict(session.execute(select(User.id, User.username).where(User.id.in_(user_ids))).all())


def require_bound_inspector(session, actor_id, worker_code):
    user = session.get(User, actor_id, with_for_update={"read": True}, populate_existing=True)
    if (user is None or not user.enabled or user.deleted_at is not None
            or user.position != "worker" or user.department_code != "qc" or user.worker_code != worker_code):
        raise DomainError("inspection_actor_denied", "只能登记本人被指派的检验结果", status_code=403)
