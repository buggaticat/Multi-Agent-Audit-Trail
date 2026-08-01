"""Human-readable help text for the Audit Trail SDK."""

from __future__ import annotations


_READ_INPUTS: tuple[str, ...] = (
    "`period`: Dashboard period. Use `24h`, `7d`, or `30d`.",
    "`project_id`: Optional project override.",
    "`database_url`: Optional database URL.",
    "`database_path`: Optional SQLite file path.",
)

_WINDOW_INPUTS: tuple[str, ...] = (
    "`window`: Analytics window. Use `1h`, `1d`, or `1m`.",
    "`period`: Dashboard period. Use `24h`, `7d`, or `30d`.",
    "`project_id`: Optional project override.",
    "`database_url`: Optional database URL.",
    "`database_path`: Optional SQLite file path.",
)

_FUNCTION_DOCS: list[tuple[str, tuple[str, ...], str]] = [
    (
        'activity(*, period="24h", project_id=None, database_url=None, database_path=None) -> list[dict[str, Any]]',
        _READ_INPUTS,
        "Activity rows as `list[dict[str, Any]]`.",
    ),
    (
        'agents(*, period="24h", project_id=None, database_url=None, database_path=None) -> list[dict[str, Any]]',
        _READ_INPUTS,
        "Agent rows as `list[dict[str, Any]]`.",
    ),
    (
        'cost_analytics(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _WINDOW_INPUTS,
        "The cost analytics window as `dict[str, Any]`.",
    ),
    (
        'cost_by_model(*, period="24h", project_id=None, database_url=None, database_path=None) -> list[dict[str, Any]]',
        _READ_INPUTS,
        "Cost-by-model rows as `list[dict[str, Any]]`.",
    ),
    (
        'dashboard(*, period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _READ_INPUTS,
        "The full dashboard payload as `dict[str, Any]`.",
    ),
    (
        "help() -> str",
        (),
        "Alias for `help_text()`.",
    ),
    (
        "help_text() -> str",
        (),
        "The full SDK help string.",
    ),
    (
        'kpi_deltas(*, period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, float | None]',
        _READ_INPUTS,
        "The KPI delta mapping as `dict[str, float | None]`.",
    ),
    (
        'kpis(*, period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _READ_INPUTS,
        "The KPI block as `dict[str, Any]`.",
    ),
    (
        'list_logs(*, period="24h", search="", event_type=None, limit=100, offset=0, project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        (
            "`period`: Log period. Use `1h`, `24h`, `7d`, `30d`, or `all`.",
            "`search`: Case-insensitive substring filter.",
            "`event_type`: Optional exact event type filter.",
            "`limit`: Maximum rows to return.",
            "`offset`: Starting row offset.",
            "`project_id`: Optional project override.",
            "`database_url`: Optional database URL.",
            "`database_path`: Optional SQLite file path.",
        ),
        "The paginated log payload as `dict[str, Any]`.",
    ),
    (
        'llm_analytics(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _WINDOW_INPUTS,
        "The LLM analytics window as `dict[str, Any]`.",
    ),
    (
        'reliability(*, period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, int]',
        _READ_INPUTS,
        "The reliability counters as `dict[str, int]`.",
    ),
    (
        'root_p95_duration_ms(*, period="24h", project_id=None, database_url=None, database_path=None) -> float',
        _READ_INPUTS,
        "The root-span p95 duration as a float.",
    ),
    (
        'success_rate(*, period="24h", project_id=None, database_url=None, database_path=None) -> float',
        _READ_INPUTS,
        "The success rate as a float percentage.",
    ),
    (
        'token_analytics(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _WINDOW_INPUTS,
        "The token analytics window as `dict[str, Any]`.",
    ),
    (
        'tool_analytics(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _WINDOW_INPUTS,
        "The tool analytics window as `dict[str, Any]`.",
    ),
    (
        'total_cost_usd(*, period="24h", project_id=None, database_url=None, database_path=None) -> float',
        _READ_INPUTS,
        "The total cost as a float in USD.",
    ),
    (
        'total_input_tokens(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> int',
        _WINDOW_INPUTS,
        "The input-token total as an int.",
    ),
    (
        'total_output_tokens(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> int',
        _WINDOW_INPUTS,
        "The output-token total as an int.",
    ),
    (
        'total_tokens(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> int',
        _WINDOW_INPUTS,
        "The total-token count as an int.",
    ),
    (
        'total_traces(*, period="24h", project_id=None, database_url=None, database_path=None) -> int',
        _READ_INPUTS,
        "The total trace count as an int.",
    ),
    (
        'trace_analytics(*, window="1h", period="24h", project_id=None, database_url=None, database_path=None) -> dict[str, Any]',
        _WINDOW_INPUTS,
        "The trace analytics window as `dict[str, Any]`.",
    ),
    (
        'trace_count(*, period="24h", project_id=None, database_url=None, database_path=None) -> int',
        _READ_INPUTS,
        "Alias for `total_traces(...)`; returns the same int.",
    ),
    (
        'wrap(client, tracer=None, cost_calculator=None, provider=None) -> Any',
        (
            "`client`: Supported OpenAI or Anthropic client instance.",
            "`tracer`: Optional `Tracer` instance.",
            "`cost_calculator`: Optional callable that returns a float cost or `None`.",
            "`provider`: Optional provider override, `openai` or `anthropic`.",
        ),
        "The same client object, instrumented in place and wired to local persistence when no sender is configured.",
    ),
]


def _render_help_text() -> str:
    lines: list[str] = [
        "Audit Trail SDK",
        "",
        "Logging:",
        "  `wrap(...)` instruments supported OpenAI and Anthropic clients and",
        "  automatically writes completed spans to the configured local database.",
        "  It uses `DATABASE_URL` and `AUDIT_TRAIL_PROJECT_ID` when present,",
        "  otherwise `sqlite:///./audit_trail.db` and project `default`.",
        "",
        "Public functions from `audit_trail.sdk`:",
    ]
    for signature, inputs, returns in _FUNCTION_DOCS:
        lines.append(f"  `{signature}`")
        lines.append("      Inputs:")
        if inputs:
            for line in inputs:
                lines.append(f"        {line}")
        else:
            lines.append("        None.")
        lines.append("      Returns:")
        lines.append(f"        {returns}")
        lines.append("")
    return "\n".join(lines).rstrip()


SDK_HELP_TEXT = _render_help_text()


def help_text() -> str:
    """Return the SDK help text."""

    return SDK_HELP_TEXT


def help() -> str:
    """Alias for ``help_text``."""

    return help_text()
