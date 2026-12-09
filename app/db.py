from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config


def _make_engine():
    url = config.DATABASE_URL
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _foreign_keys(conn, _record):
            conn.execute("PRAGMA foreign_keys=ON")

        return engine
    # pool_pre_ping: cloud databases drop idle connections (Neon scales to zero).
    # prepare_threshold=None: safe behind a transaction-mode connection pooler.
    return create_engine(url, pool_pre_ping=True, pool_recycle=280, pool_size=3,
                         max_overflow=5, connect_args={"prepare_threshold": None})


engine = _make_engine()
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as session:
        yield session
