from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def create_database(database_url: str):
    # Engine 管理连接，SessionLocal 负责按需创建独立 Session。
    options = {"connect_args": {"check_same_thread": False}} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, **options)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)
