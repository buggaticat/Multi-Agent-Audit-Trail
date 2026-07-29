from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import inspect, text

from backend.api.ingest import router as ingest_router
from backend.api.observability import router as observability_router
from backend.chatbot.agent.tools import close_chatbot_engine
from backend.chatbot.api.routes import close_chat_graph, router as chatbot_router
from database.database import Base, engine
from database import db_models  # noqa: F401 - registers ORM metadata


def _ensure_tool_calls_column() -> None:
    inspector = inspect(engine)
    if "spans" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("spans")}
    if "tool_calls" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE spans ADD COLUMN tool_calls JSON"))


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Use migrations in production. This keeps local development immediately runnable.
    Base.metadata.create_all(bind=engine)
    _ensure_tool_calls_column()
    try:
        yield
    finally:
        await close_chat_graph()
        await close_chatbot_engine()


app = FastAPI(title="AuditAgent API", version="0.1.0", lifespan=lifespan)
app.include_router(ingest_router)
app.include_router(observability_router)
app.include_router(chatbot_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
