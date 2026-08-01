import atexit
import json
import logging
import queue
import threading
import time
import httpx

from typing import List
 
from ..logging_core.tracer import Span

logger = logging.getLogger("auditagent.sender")

class AsyncEventSender:
    """
    Background-thread batch sender for Span objects.
 
    Instantiated once by configure() and injected into the Tracer singleton
    via tracer.set_sender(sender).  Never instantiate this directly.
    """
    def __init__(
        self,
        api_key:              str,
        project_id:           str,
        backend_url:          str,
        batch_size:           int   = 20,
        flush_interval_seconds: float = 2.0,
        max_retries:          int   = 3,
        retry_base_delay:     float = 0.5,   # seconds; doubles each retry
        http_timeout:         float = 10.0,
    ):
        self._api_key               = api_key.strip()
        self._project_id            = project_id
        self._ingest_url            = backend_url.rstrip("/") + "/api/ingest"
        self._batch_size            = batch_size
        self._flush_interval        = flush_interval_seconds
        self._max_retries           = max_retries
        self._retry_base_delay      = retry_base_delay
        self._http_timeout          = http_timeout
 
        self._queue: queue.Queue    = queue.Queue()
        self._shutdown_event        = threading.Event()
        self._flushed_event         = threading.Event()
 
        # Reusable HTTP client — keeps a connection pool alive across batches.
        self._http = httpx.Client(timeout=http_timeout)
        self._warned_missing_api_key = False
 
        # Daemon thread — exits automatically if the main thread dies without
        # calling shutdown().  atexit provides a cleaner final flush.
        self._thread = threading.Thread(
            target=self._run,
            name="auditagent-sender",
            daemon=True,
        )
        self._thread.start()
        atexit.register(self.shutdown)

# ── Public API ────────────────────────────────────────────────────────────

    def enqueue(self, span: Span) -> None:
        """
        Add a completed span to the outbound queue.
        Non-blocking — returns immediately.
        Called by Span.end().
        """
        if self._shutdown_event.is_set():
            logger.warning("auditagent: enqueue called after shutdown — span dropped.")
            return
        try:
            self._queue.put_nowait(span.to_dict())
        except queue.Full:
            logger.warning("auditagent: send queue full — span dropped.")

    def flush(self, timeout: float = 10.0) -> bool:
        """
        Block until the queue is empty or `timeout` seconds have elapsed.
        Returns True if fully flushed, False if timed out.
        """
        self._flushed_event.clear()
        if self._queue.empty():
            return True
        return self._flushed_event.wait(timeout=timeout)

    def shutdown(self, timeout: float = 15.0) -> None:
        """
        Flush remaining spans and stop the background thread.
        Safe to call multiple times.
        Registered automatically with atexit.
        """
        if self._shutdown_event.is_set():
            return
        self._shutdown_event.set() 
        self._thread.join(timeout = timeout)
        try:
            self._http.close()
        except Exception:
            pass

# ── Background thread ─────────────────────────────────────────────────────

    def _run(self) -> None:
        """Main loop of the background sender thread."""
        # Runs as long as shutdown is not called
        while not self._shutdown_event.is_set():
            batch = self._drain(max_items = self._batch_size)
            if batch:
                self._send_with_retry(batch)
            else:
                self._flushed_event.set()
            self._shutdown_event.wait(timeout=self._flush_interval)
        while not self._queue.empty():
            batch = self._drain(max_items = self._batch_size)
            if batch:
                self._send_with_retry(batch)
        self._flushed_event.set()

    def _drain(self, max_items: int) -> List[dict]:
        """Pull up to max_items from the queue without blocking."""
        batch: List[dict] = []
        for _ in range(max_items):
            try:
                batch.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return batch
    
    # ── HTTP delivery ─────────────────────────────────────────────────────────

    def _send_with_retry(self, batch: List[dict]) -> None:
        """POST a batch to /api/ingest, retrying on transient failures."""
        payload = json.dumps({
            "project_id": self._project_id,
            "spans":      batch,
        })
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        elif not self._warned_missing_api_key:
            logger.warning(
                "auditagent: ingest api key is empty; sending spans without an Authorization header."
            )
            self._warned_missing_api_key = True
        delay = self._retry_base_delay
        for attempt in range(1, self._max_retries + 1):
            try:
                response = self._http.post(
                    self._ingest_url,
                    content=payload, 
                    headers=headers,
                )
                if response.status_code == 200:
                    logger.debug(
                        "auditagent: sent %d span(s) → %s",
                        len(batch), response.json().get("accepted", "?"),
                    )
                    return
                # 4xx errors are not retryable (bad auth, bad payload).
                if 400 <= response.status_code < 500:
                    logger.error(
                        "auditagent: ingest rejected (HTTP %d) — batch dropped. body: %s",
                        response.status_code, response.text[:200],
                    )
                    return
                # 5xx — retryable.
                logger.warning(
                    "auditagent: ingest HTTP %d (attempt %d/%d) — retrying in %.1fs",
                    response.status_code, attempt, self._max_retries, delay,
                )
            except Exception as exc:
                logger.warning(
                    "auditagent: send error (attempt %d/%d): %s — retrying in %.1fs",
                    attempt, self._max_retries, exc, delay,
                )
            time.sleep(delay)
            delay *= 2    # exponential backoff
        
        logger.error(
            "auditagent: batch of %d span(s) dropped after %d failed attempts.",
            len(batch), self._max_retries,
        )
