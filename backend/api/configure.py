"""
SDK configuration.
 
Call configure() once at application startup before any agent code runs.
It wires the AsyncEventSender into the Tracer singleton so every span.end()
automatically delivers data to the backend.
 
Usage:
    import auditagent
    auditagent.configure(
        api_key     = "aa-...",
        project_id  = "proj_abc",
        backend_url = "http://localhost:8000",   # or your deployed URL
    )

If `api_key` is blank, the sender will skip the Authorization header and rely
on an open ingest endpoint. That is useful for local dev mode, but a backend
with `AUDITAGENT_INGEST_KEY` set still requires a non-empty key.
"""
 
from __future__ import annotations
 
from dataclasses import dataclass, field
from typing import Optional
 
from .sender import AsyncEventSender
from ..logging_core.tracer import tracer as _tracer
 
# Module-level config singleton — readable by other SDK modules (e.g. interceptors).
_config: Optional["AuditConfig"] = None
 
 
@dataclass
class AuditConfig:
    """All runtime configuration for the AuditAgent SDK."""
 
    # Required
    api_key:    str
    project_id: str
 
    # Optional — defaults work for local development
    backend_url:             str   = "http://localhost:8000"
    batch_size:              int   = 20
    flush_interval_seconds:  float = 2.0
    max_retries:             int   = 3
    http_timeout:            float = 10.0
 
    # Populated by configure() after the sender is created
    _sender: Optional[AsyncEventSender] = field(default=None, repr=False)
 
 
def configure(
    api_key:                   str,
    project_id:                str,
    backend_url:               str   = "http://localhost:8000",
    batch_size:                int   = 20,
    flush_interval_seconds:    float = 2.0,
    max_retries:               int   = 3,
    http_timeout:              float = 10.0,
) -> AuditConfig:
    """
    Initialise the AuditAgent SDK.
 
    Creates the AsyncEventSender and injects it into the Tracer singleton.
    Must be called once before any agent code runs.
    Calling again replaces the previous configuration (the old sender is shut down).
 
    Returns the AuditConfig for inspection or testing.
    """
    global _config
 
    # Shut down any existing sender cleanly before replacing it.
    if _config is not None and _config._sender is not None:
        _config._sender.shutdown(timeout=5.0)
 
    sender = AsyncEventSender(
        api_key                = api_key,
        project_id             = project_id,
        backend_url            = backend_url,
        batch_size             = batch_size,
        flush_interval_seconds = flush_interval_seconds,
        max_retries            = max_retries,
        http_timeout           = http_timeout,
    )
 
    # Inject sender into the Tracer singleton so Span.end() can enqueue.
    _tracer.set_sender(sender)
 
    _config = AuditConfig(
        api_key                = api_key,
        project_id             = project_id,
        backend_url            = backend_url,
        batch_size             = batch_size,
        flush_interval_seconds = flush_interval_seconds,
        max_retries            = max_retries,
        http_timeout           = http_timeout,
        _sender                = sender,
    )
    return _config
 
 
def get_config() -> Optional[AuditConfig]:
    """Return the current config, or None if configure() has not been called."""
    return _config
 
 
def is_configured() -> bool:
    return _config is not None
 
 
def flush(timeout: float = 10.0) -> bool:
    """
    Flush all pending spans to the backend.
    Returns True if fully flushed, False if timed out.
    Useful in tests or before process exit.
    """
    if _config is None or _config._sender is None:
        return True
    return _config._sender.flush(timeout=timeout)
 
 
def shutdown(timeout: float = 15.0) -> None:
    """
    Flush and stop the background sender thread.
    Called automatically via atexit — only call manually if you need
    to ensure delivery before a specific point in your code.
    """
    if _config is not None and _config._sender is not None:
        _config._sender.shutdown(timeout=timeout)
 
