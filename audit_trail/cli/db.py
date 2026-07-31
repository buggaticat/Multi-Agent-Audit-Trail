"""Database helpers for local SDK reads and database bootstrap.

This module keeps the low-level engine/session setup in one place while
reusing the existing SQLAlchemy models already defined by the project.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def database_url_from_path(database_path: str | Path) -> str:
    """Convert a filesystem path into a SQLite URL."""

    path = Path(database_path).expanduser()
    try:
        absolute = path.resolve()
    except FileNotFoundError:
        absolute = path.absolute()
    return f"sqlite:///{absolute.as_posix()}"


def normalize_database_url(database_url: str | None = None, database_path: str | Path | None = None) -> str:
    """Resolve the database URL from an explicit URL, a path, or the default."""

    if database_url:
        return database_url
    if database_path:
        return database_url_from_path(database_path)
    return "sqlite:///./audit_trail.db"


def create_engine_for_url(database_url: str) -> Engine:
    """Create an engine for the requested database URL."""

    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True, echo=False)


def create_session_factory(database_url: str) -> sessionmaker[Session]:
    """Create a session factory bound to the given database URL."""

    engine = create_engine_for_url(database_url)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(database_url: str) -> Iterator[Session]:
    """Open one SQLAlchemy session and close it automatically afterwards."""

    factory = create_session_factory(database_url)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def ensure_schema(engine: Engine) -> None:
    """Apply lightweight schema compatibility fixes for local databases."""

    inspector = inspect(engine)
    if "spans" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("spans")}
    if "tool_calls" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE spans ADD COLUMN tool_calls JSON"))


def init_database(database_url: str | None = None, database_path: str | Path | None = None) -> str:
    """Create the tables for the configured database and return the resolved URL."""

    resolved = normalize_database_url(database_url, database_path)
    from database.database import Base
    from database import db_models  # noqa: F401 - registers ORM models

    engine = create_engine_for_url(resolved)
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    return resolved
