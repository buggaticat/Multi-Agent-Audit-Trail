from __future__ import annotations

import re
from typing import Any

from sqlglot import exp, parse
from sqlglot.errors import ParseError

from backend.chatbot.config import config

_REDACTED = "[REDACTED]"
_SENSITIVE_VALUE_PATTERNS = (
    re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"(?i)(api[_-]?key|password|secret|access[_-]?token)\s*[:=]\s*[^\s,;]+"),
)
_BLOCKED_FUNCTIONS = {"pg_sleep", "sleep", "benchmark", "load_file", "readfile"}
_MUTATING_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,
    exp.Merge,
)


def _is_sensitive_key(key: Any) -> bool:
    normalized = str(key).lower().replace("-", "_")
    return normalized in config.sensitive_keys or any(
        marker in normalized for marker in 
        ("authorization", "apikey", "token", "cookie", "password", "secret", "attachments")
    )


def _sanitize_string(value: str) -> str:
    cleaned = value
    for pattern in _SENSITIVE_VALUE_PATTERNS:
        cleaned = pattern.sub(_REDACTED, cleaned)
    if len(cleaned) > config.max_cell_chars:
        cleaned = f"{cleaned[: config.max_cell_chars]}…[TRUNCATED]"
    return cleaned


def sanitize_for_llm(value: Any) -> Any:
    """Recursively redact secret-bearing keys and common secret values."""
    if isinstance(value, dict):
        return {
            key: _REDACTED if _is_sensitive_key(key) else sanitize_for_llm(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [sanitize_for_llm(item) for item in value]
    if isinstance(value, str):
        return _sanitize_string(value)
    return value


def parse_read_only_sql(sql: str, allowed_relations: set[str] | frozenset[str] | None = None) -> exp.Expression:
    """Parse one read-only query and ensure it only uses approved logical views."""
    if not sql or not sql.strip():
        raise ValueError("SQL cannot be empty.")
    if ";" in sql.strip().rstrip(";"):
        raise ValueError("Multiple SQL statements are not allowed.")
    if "--" in sql or "/*" in sql:
        raise ValueError("SQL comments are not allowed.")

    try:
        statements = parse(sql, read=config.sql_dialect)
    except ParseError as exc:
        raise ValueError(f"Invalid SQL: {exc}") from exc
    if len(statements) != 1:
        raise ValueError("Exactly one SQL statement is required.")

    statement = statements[0]
    if not isinstance(statement, exp.Query) or any(statement.find(node) for node in _MUTATING_NODES):
        raise ValueError("Only read-only SELECT queries are allowed.")

    relation_allowlist = set(allowed_relations or config.allowed_relations)
    cte_names = {cte.alias_or_name.lower() for cte in statement.find_all(exp.CTE)}
    referenced = {table.name.lower() for table in statement.find_all(exp.Table)} - cte_names
    unknown = referenced - relation_allowlist
    if unknown:
        raise ValueError(f"Query references non-allowlisted relation(s): {sorted(unknown)}")
    if not referenced:
        raise ValueError("Query must reference at least one approved relation.")

    functions: set[str] = set()
    for function in statement.find_all(exp.Func):
        if function.sql_name():
            functions.add(function.sql_name().lower())
        if function.name:
            functions.add(function.name.lower())
    blocked = functions & _BLOCKED_FUNCTIONS
    if blocked:
        raise ValueError(f"Unsafe SQL function(s): {sorted(blocked)}")
    return statement


def validate_read_only_sql(sql: str, allowed_relations: set[str] | frozenset[str] | None = None) -> None:
    parse_read_only_sql(sql, allowed_relations)


def enforce_result_limit(sql: str, default_limit: int, max_limit: int) -> str:
    """Wrap a validated query with a server-controlled result limit."""
    statement = parse_read_only_sql(sql)
    requested = default_limit
    limit = statement.args.get("limit")
    if limit and isinstance(limit.expression, exp.Literal) and limit.expression.is_int:
        requested = int(limit.expression.this)
    bounded = min(max(1, requested), max_limit)
    normalized = sql.strip().rstrip(";")
    return f"SELECT * FROM ({normalized}) AS chatbot_bounded_result LIMIT {bounded}"
