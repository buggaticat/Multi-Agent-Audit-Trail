"""Public wrapper entrypoint for supported model SDKs."""

from __future__ import annotations

import logging
import os
from typing import Any, Callable, Optional

from backend.api.ingest import SpanPayload, _get_prev_hash, _upsert_trace, _write_span
from backend.logging_core.tracer import Tracer, tracer as _default_tracer
from backend.logging_core.wrapper import wrap as _backend_wrap

from ..cli.config import load_settings
from ..cli.db import init_database, session_scope

logger = logging.getLogger("audit_trail.sdk")


class _LocalDatabaseSender:
    """Synchronous local sink implementing the tracer sender contract."""

    def __init__(self, *, database_url: str, project_id: str) -> None:
        self.database_url = database_url
        self.project_id = project_id

    def enqueue(self, span: Any) -> None:
        payload = SpanPayload.model_validate(span.to_dict())
        with session_scope(self.database_url) as db:
            try:
                previous_hash = _get_prev_hash(payload.trace_id, db)
                _upsert_trace(payload, self.project_id, db)
                _write_span(payload, previous_hash, db)
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Failed to persist Audit Trail span %s", payload.span_id)


def _project_id_from_env() -> str:
    return (
        os.environ.get("AUDIT_TRAIL_PROJECT_ID")
        or os.environ.get("AUDITAGENT_PROJECT_ID")
        or load_settings().project_id
    )


def _ensure_local_sender(tracer_instance: Tracer) -> None:
    if getattr(tracer_instance, "_sender", None) is not None:
        return

    settings = load_settings()
    database_url = init_database(database_url=settings.database_url)
    tracer_instance.set_sender(
        _LocalDatabaseSender(
            database_url=database_url,
            project_id=_project_id_from_env(),
        )
    )


def wrap(
    client: Any,
    tracer: Optional[Tracer] = None,
    cost_calculator: Optional[Callable[..., Optional[float]]] = None,
    provider: Optional[str] = None,
) -> Any:
    """Instrument a supported client and persist completed spans locally by default."""

    tracer_instance = tracer or _default_tracer
    _ensure_local_sender(tracer_instance)
    return _backend_wrap(
        client,
        tracer=tracer_instance,
        cost_calculator=cost_calculator,
        provider=provider,
    )

__all__ = ["wrap"]
