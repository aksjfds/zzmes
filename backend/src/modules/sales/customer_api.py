"""Customer directory references for transactions using the rebuilt schema."""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from modules.sales.persistence import Customer


def customer_search(term: str):
    return or_(
        Customer.code.icontains(term, autoescape=True),
        Customer.name.icontains(term, autoescape=True),
    )


def customer_names_projection():
    return select(Customer.code, Customer.name).subquery()


def matching_customer_codes_query(term: str):
    return select(Customer.code).where(customer_search(term))


def customer_codes_matching(session: Session, term: str) -> set[str]:
    return set(session.scalars(matching_customer_codes_query(term)))


def customer_names_by_codes(session: Session, numbers: set[str]) -> dict[str, str]:
    if not numbers:
        return {}
    statement = select(Customer.code, Customer.name).where(
        Customer.code.in_(numbers)
    )
    return {number: name for number, name in session.execute(statement)}


def missing_customer_codes(session: Session, numbers: set[str]) -> set[str]:
    if not numbers:
        return set()
    existing = session.scalars(select(Customer.code).where(Customer.code.in_(numbers)))
    return numbers.difference(existing)
