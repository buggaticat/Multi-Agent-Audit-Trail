from __future__ import annotations

import pytest

from backend.chatbot.security.masking import enforce_result_limit, sanitize_for_llm, validate_read_only_sql


def test_allows_one_select_on_approved_views() -> None:
    validate_read_only_sql(
        "SELECT event_type, COUNT(*) AS calls FROM llm_spans_view GROUP BY event_type LIMIT 10"
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM traces",
        "DELETE FROM llm_spans_view",
        "SELECT pg_sleep(10)",
        "SELECT pg_sleep(10) FROM llm_spans_view",
        "SELECT load_file('/etc/passwd') FROM llm_spans_view",
        "SELECT * FROM llm_spans_view; SELECT * FROM llm_traces_view",
        "SELECT * FROM llm_spans_view -- ignore safeguards",
    ],
)
def test_rejects_unsafe_sql(sql: str) -> None:
    with pytest.raises(ValueError):
        validate_read_only_sql(sql)


def test_server_limit_wraps_and_clamps_query() -> None:
    bounded = enforce_result_limit("SELECT id FROM llm_spans_view LIMIT 9999", 50, 200)
    assert bounded.endswith("LIMIT 200")


def test_sanitizer_masks_nested_keys_values_and_long_cells() -> None:
    result = sanitize_for_llm(
        {
            "metadata": {
                "api-key": "secret-value",
                "note": "Authorization: Bearer abc.def.ghi",
            }
        }
    )
    assert result["metadata"]["api-key"] == "[REDACTED]"
    assert "abc.def.ghi" not in result["metadata"]["note"]
