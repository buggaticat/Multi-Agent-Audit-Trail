"""Command-line interface for the Audit Trail package."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Sequence
from urllib.error import URLError
from urllib.request import urlopen

from .config import load_settings
from .help import help_text
from .db import database_url_from_path, init_database

ROOT = Path(__file__).resolve().parents[2]


def _workspace_root() -> Path:
    """Find the repository root that contains the pnpm workspace."""

    override = os.environ.get("AUDIT_TRAIL_WORKSPACE_ROOT")
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_dir():
            return candidate.resolve()

    for start in (Path.cwd(), ROOT):
        for path in (start, *start.parents):
            if (path / "pnpm-workspace.yaml").is_file() and (path / "apps" / "web" / "package.json").is_file():
                return path

    return ROOT


def _build_parser() -> argparse.ArgumentParser:
    """Create the top-level parser and subcommands."""

    parser = argparse.ArgumentParser(prog="audit_trail")
    parser.add_argument("--database-url", default=None, help="Override the database URL for this invocation.")
    parser.add_argument("--database-path", default=None, help="Shortcut for a SQLite database file path.")
    parser.add_argument("--project-id", default=None, help="Override the default project id for this invocation.")

    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run the local website.")
    run_subparsers = run_parser.add_subparsers(dest="run_command", required=True)
    logs_parser = run_subparsers.add_parser("logs", help="Start the backend and web app for the local website.")
    logs_parser.add_argument("--host", default=None, help="Host to bind the backend to.")
    logs_parser.add_argument("--port", type=int, default=None, help="Port to bind the backend to.")

    init_parser = subparsers.add_parser("init-db", help="Create or migrate the local database.")
    init_parser.add_argument("--quiet", action="store_true", help="Suppress the confirmation message.")

    doctor_parser = subparsers.add_parser("doctor", help="Check the local environment and database wiring.")
    doctor_parser.add_argument("--quiet", action="store_true", help="Suppress the status summary.")

    help_parser = subparsers.add_parser("help", help="Show CLI or SDK help.")
    help_parser.add_argument("topic", nargs="?", choices=("cli", "sdk"), default="cli", help="Help topic to show.")

    return parser


def _resolved_database_url(args: argparse.Namespace) -> str:
    """Resolve the database URL from CLI flags and process settings."""

    settings = load_settings()
    if args.database_url:
        return args.database_url
    if args.database_path:
        return database_url_from_path(args.database_path)
    return settings.database_url


def _resolved_project_id(args: argparse.Namespace) -> str:
    """Resolve the project id from CLI flags or process settings."""

    settings = load_settings()
    return args.project_id or settings.project_id


def _backend_url(host: str, port: int) -> str:
    """Return the browser-facing backend URL for local development."""

    effective_host = "localhost" if host in {"0.0.0.0", "::", ""} else host
    return f"http://{effective_host}:{port}"


def _backend_environment(args: argparse.Namespace, *, host: str, port: int) -> dict[str, str]:
    """Build the environment for backend and web app processes."""

    env = os.environ.copy()
    database_url = _resolved_database_url(args)
    project_id = _resolved_project_id(args)
    env["DATABASE_URL"] = database_url
    env["AUDITAGENT_PROJECT_ID"] = project_id
    env["AUDIT_TRAIL_PROJECT_ID"] = project_id
    env["AUDITAGENT_API_URL"] = _backend_url(host, port)
    env["NEXT_PUBLIC_AUDITAGENT_PROJECT_ID"] = project_id
    return env


def _print_status(message: str) -> None:
    print(message)


def _wait_for_backend(
    base_url: str,
    backend_process: subprocess.Popen[str] | None = None,
    timeout_seconds: float = 20.0,
) -> tuple[bool, str | None]:
    """Wait until the local backend responds to /health."""

    deadline = time.monotonic() + timeout_seconds
    health_url = f"{base_url.rstrip('/')}/health"
    while time.monotonic() < deadline:
        if backend_process is not None and backend_process.poll() is not None:
            return False, "The backend exited before it became ready. Check the backend output above."
        try:
            with urlopen(health_url, timeout=1.0) as response:
                if response.status == 200:
                    return True, None
        except URLError:
            time.sleep(0.5)
    return False, "The backend did not become ready in time."


def _run_logs(args: argparse.Namespace) -> int:
    """Start the backend and web app for the local website."""

    settings = load_settings()
    host = args.host or settings.host
    port = args.port or settings.port
    env = _backend_environment(args, host=host, port=port)
    workspace_root = _workspace_root()
    if not (workspace_root / "pnpm-workspace.yaml").is_file():
        _print_status(
            "Could not locate the pnpm workspace. Run this command from the repository root "
            "or set AUDIT_TRAIL_WORKSPACE_ROOT to that directory."
        )
        return 1
    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.main:app",
        "--host",
        host,
        "--port",
        str(port),
    ]
    backend_kwargs: dict[str, object] = {"cwd": workspace_root, "env": env}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        backend_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    backend_process = subprocess.Popen(backend_cmd, **backend_kwargs)  # type: ignore[arg-type]
    backend_url = env["AUDITAGENT_API_URL"]

    try:
        ready, message = _wait_for_backend(backend_url, backend_process)
        if not ready:
            raise RuntimeError(message or "The backend did not become ready in time.")

        _print_status(f"Backend ready at {backend_url}")
        _print_status("Starting the local web app.")

        webapp_cmd = ["pnpm", "--filter", "@audit-trail/web", "run", "dev"]
        webapp_kwargs: dict[str, object] = {"cwd": workspace_root, "env": env}
        completed = subprocess.run(webapp_cmd, check=False, **webapp_kwargs)
        return completed.returncode
    except FileNotFoundError:
        _print_status("pnpm was not found. Install Node.js and pnpm, or run the web app with pnpm directly.")
        return 1
    except RuntimeError as exc:
        _print_status(str(exc))
        return 1
    finally:
        backend_process.terminate()
        try:
            backend_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            backend_process.kill()


def _cmd_init_db(args: argparse.Namespace) -> int:
    """Create or update the local database schema."""

    try:
        resolved = init_database(database_url=args.database_url, database_path=args.database_path)
        if not args.quiet:
            _print_status(f"Initialized database: {resolved}")
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI should report clean failures
        _print_status(f"Failed to initialize database: {exc}")
        return 1


def _cmd_doctor(args: argparse.Namespace) -> int:
    """Check whether the package can read the configured database."""

    try:
        settings = load_settings()
        database_url = _resolved_database_url(args)
        init_database(database_url=database_url, database_path=args.database_path)
        if not args.quiet:
            _print_status("Database: OK")
            _print_status(f"Project: {_resolved_project_id(args)}")
            _print_status(f"Backend URL: {settings.backend_url}")
            _print_status(f"Web URL: {settings.web_url}")
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI should report clean failures
        _print_status(f"Doctor check failed: {exc}")
        return 1


def _cmd_help(args: argparse.Namespace) -> int:
    """Print the CLI or SDK help text."""

    _print_status(help_text(args.topic))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entrypoint for the ``audit_trail`` console script."""

    parser = _build_parser()
    try:
        args = parser.parse_args(argv)

        if args.command == "run" and args.run_command == "logs":
            return _run_logs(args)
        if args.command == "init-db":
            return _cmd_init_db(args)
        if args.command == "doctor":
            return _cmd_doctor(args)
        if args.command == "help":
            return _cmd_help(args)

        parser.error("Unsupported command")
        return 1
    except KeyboardInterrupt:
        _print_status("Cancelled.")
        return 130
    except Exception as exc:  # noqa: BLE001 - CLI should report clean failures
        _print_status(f"CLI error: {exc}")
        return 1
