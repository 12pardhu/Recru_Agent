"""Shared SQLAlchemy engine/session factory.

Production PostgreSQL mode is explicit and fails closed if DATABASE_URL is absent.
The existing pilot continues to use its legacy SQLite modules until each domain is
migrated and cut over deliberately; this module never silently switches backends.
"""
import os
from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

def normalize_database_url(url: str) -> str:
    url = url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url

def database_url() -> str:
    backend = os.getenv("RECRU_DATABASE_BACKEND", "legacy_sqlite").strip().lower()
    url = os.getenv("DATABASE_URL", "").strip()
    if backend == "postgres":
        if not url:
            raise RuntimeError("RECRU_DATABASE_BACKEND=postgres requires DATABASE_URL; refusing SQLite fallback.")
        if not (url.startswith("postgres://") or url.startswith("postgresql://") or url.startswith("postgresql+psycopg://")):
            raise RuntimeError("PostgreSQL backend requires a PostgreSQL DATABASE_URL.")
        return normalize_database_url(url)
    if backend == "sqlalchemy_sqlite":
        return url or "sqlite:///./data/recru_agent_sqlalchemy.db"
    if backend == "legacy_sqlite":
        return ""
    raise RuntimeError("Unsupported RECRU_DATABASE_BACKEND. Use legacy_sqlite, sqlalchemy_sqlite, or postgres.")

@lru_cache(maxsize=1)
def get_engine() -> Engine:
    url = database_url()
    if not url:
        raise RuntimeError("The shared SQLAlchemy engine is not enabled while legacy SQLite modules remain active.")
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5,
                         pool_recycle=1800, connect_args=connect_args)

def get_session_factory():
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)

def session_scope():
    """Context manager yielding a session with commit/rollback semantics."""
    from contextlib import contextmanager
    @contextmanager
    def _scope():
        session = get_session_factory()()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    return _scope()
