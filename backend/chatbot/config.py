from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


_WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
for candidate in (
    Path.cwd() / ".env",
    Path.cwd() / ".env.local",
    _WORKSPACE_ROOT / "backend" / ".env",
    _WORKSPACE_ROOT / "backend" / ".env.local",
    _WORKSPACE_ROOT / ".env",
    _WORKSPACE_ROOT / ".env.local",
):
    _load_env_file(candidate)

def _env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.environ.get(name, str(default))))
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer.") from exc


@dataclass(frozen=True)
class ChatbotConfig:
    """Runtime configuration for the log-analysis chatbot."""

    model_name: str = os.environ.get("CHATBOT_MODEL", "gpt-5.4-mini")
    chatbot_database_url: str = os.environ.get(
        "CHATBOT_DATABASE_URL",
        os.environ.get("DATABASE_URL", "sqlite:///./audit_tool.db"),
    )
    sql_dialect: str | None = os.environ.get("CHATBOT_SQL_DIALECT") or None
    max_rows: int = _env_int("CHATBOT_MAX_ROWS", 200)
    default_limit: int = _env_int("CHATBOT_DEFAULT_LIMIT", 50)
    max_tool_iterations: int = _env_int("CHATBOT_MAX_TOOL_ITERATIONS", 8)
    model_timeout_seconds: int = _env_int("CHATBOT_MODEL_TIMEOUT_SECONDS", 90)
    sql_timeout_seconds: int = _env_int("CHATBOT_SQL_TIMEOUT_SECONDS", 15)
    max_cell_chars: int = _env_int("CHATBOT_MAX_CELL_CHARS", 4_000)
    auth_required: bool = _env_bool("CHATBOT_AUTH_REQUIRED", True)
    # Development-only: record this chatbot's own execution in the trace DB.
    trace_self: bool = _env_bool("CHATBOT_TRACE_SELF", False)
    openai_api_key: str = os.environ.get("OPENAI_API_KEY", "")
    shared_api_key: str = os.environ.get("CHATBOT_API_KEY", "")
    checkpoint_path: str = os.environ.get(
        "CHATBOT_CHECKPOINT_PATH",
        str(Path(".chatbot_checkpoints.sqlite").resolve()),
    )
    allowed_relations: frozenset[str] = frozenset(
        {"llm_traces_view", "llm_spans_view", "llm_span_metrics_view"}
    )
    sensitive_keys: frozenset[str] = frozenset(
        {
            "authorization",
            "api_key",
            "apikey",
            "token",
            "access_token",
            "refresh_token",
            "cookie",
            "password",
            "secret",
            "input",
            "output",
            "input_data",
            "output_data",
            "attachments",
        }
    )


config = ChatbotConfig()
