"""
Database session management.

Creates the SQLAlchemy engine from the DATABASE_URL environment variable and
exposes get_db() as a FastAPI dependency that yields a session per request.

Usage in main.py:
    from database import Base, engine
    Base.metadata.create_all(bind=engine)   # dev / test only; use Alembic in prod

Usage as a FastAPI dependency (already wired in ingest.py):
    from database import get_db
    from sqlalchemy.orm import Session

    @router.post("/api/ingest")
    async def ingest(db: Session = Depends(get_db)):
        ...
"""

import os
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# ── Engine ─────────────────────────────────────────────────────────────────────
# Set DATABASE_URL in your environment, e.g.:
#   postgresql+psycopg2://user:pass@localhost:5432/auditagent
#   sqlite:///./auditagent.db   (dev / CI)
DATABASE_URL: str = os.environ.get(
    "DATABASE_URL",
    "sqlite:///./audit_trail.db",   # safe local default; swap for postgres in prod
)

# connect_args is only needed for SQLite (enforces WAL / thread safety).
_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=_connect_args,
    # Pool settings — tune for your workload.
    pool_pre_ping=True,      # detect stale connections
    echo=False,              # set True to log SQL (dev only)
)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,  # keep attributes accessible after commit
)


# ── Declarative base ───────────────────────────────────────────────────────────
# All ORM models inherit from this. Import it in db_models.py.
class Base(DeclarativeBase):
    pass


# ── FastAPI dependency ─────────────────────────────────────────────────────────

def get_db() -> Generator[Session, None, None]:
    """
    Yield a SQLAlchemy session for the duration of one HTTP request.
    The session is always closed in the finally block, even on error.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
