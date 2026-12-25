"""Single ORM metadata for the new schema, independent of engine configuration."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
