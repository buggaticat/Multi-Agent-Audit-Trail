from __future__ import annotations

from backend.api.sender import AsyncEventSender


class _FakeResponse:
    status_code = 200

    def json(self):
        return {"accepted": 1}


class _FakeHTTPClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def post(self, url, content=None, headers=None):  # noqa: ANN001 - test double
        self.calls.append({"url": url, "content": content, "headers": headers})
        return _FakeResponse()


def test_sender_omits_bearer_header_when_api_key_is_blank() -> None:
    sender = AsyncEventSender.__new__(AsyncEventSender)
    sender._api_key = ""
    sender._project_id = "project-a"
    sender._ingest_url = "http://example.test/api/ingest"
    sender._batch_size = 20
    sender._flush_interval = 2.0
    sender._max_retries = 1
    sender._retry_base_delay = 0.0
    sender._http_timeout = 10.0
    sender._http = _FakeHTTPClient()
    sender._warned_missing_api_key = False

    sender._send_with_retry([{"span_id": "span-1"}])

    assert sender._http.calls
    headers = sender._http.calls[0]["headers"]
    assert headers == {"Content-Type": "application/json"}
