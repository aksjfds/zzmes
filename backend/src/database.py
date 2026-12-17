from config import get_settings
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_timeout=settings.database_pool_timeout,
    pool_recycle=settings.database_pool_recycle,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


@event.listens_for(SessionLocal, "after_begin")
def select_business_schema(session, transaction, connection):
    if not transaction.nested and not session.info.get("ledger_history"):
        connection.exec_driver_sql("SET LOCAL search_path TO mes_active, public")
