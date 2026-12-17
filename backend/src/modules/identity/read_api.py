from sqlalchemy import select

from modules.identity.persistence import User


def usernames_by_ids(session, user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    return dict(session.execute(select(User.id, User.username).where(User.id.in_(user_ids))).all())


def operator_names(session, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    return dict(session.execute(select(User.id, User.display_name).where(User.id.in_(ids))).all())


def matching_operator_ids(name: str):
    return select(User.id).where(User.display_name.icontains(name, autoescape=True)
                                 | User.username.icontains(name, autoescape=True))
