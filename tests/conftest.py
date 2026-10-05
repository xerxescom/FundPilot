import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.db import models  # noqa: F401


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    with SessionLocal() as session:
        yield session


@pytest.fixture
def query_counter(db_session):
    """统计当前会话在其绑定引擎上执行的 SQL 条数（用于查询预算回归测试）。"""
    counter = {"count": 0}
    engine = db_session.get_bind()

    @event.listens_for(engine, "before_cursor_execute")
    def _count(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        counter["count"] += 1

    yield counter
    event.remove(engine, "before_cursor_execute", _count)
