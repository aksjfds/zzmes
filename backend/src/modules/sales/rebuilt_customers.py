from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from database import SessionLocal
from modules.errors import DomainError
from modules.sales.persistence_rebuilt import Customer
from modules.sales.rebuilt_customer_api import customer_search


def _serialize(customer):
    return {'code': customer.code, 'name': customer.name}


def list_customers(keyword: str | None = None):
    term = (keyword or '').strip()
    statement = select(Customer).order_by(Customer.name, Customer.code)
    if term:
        statement = statement.where(customer_search(term))
    with SessionLocal() as session:
        return [_serialize(customer) for customer in session.scalars(statement)]


def create_customer(customer_code: str | None, name: str):
    statement = (
        insert(Customer).values(code=customer_code or str(uuid4()), name=name)
        .on_conflict_do_nothing(index_elements=[Customer.code])
        .returning(Customer)
    )
    with SessionLocal.begin() as session:
        customer = session.scalar(statement)
        if customer is None:
            raise DomainError(
                'customer_no_exists', '客户档案已存在，请刷新后重新选择', status_code=409, path='code'
            )
        return _serialize(customer)
