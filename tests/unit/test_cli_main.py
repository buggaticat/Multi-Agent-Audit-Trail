from __future__ import annotations

from importlib import import_module
from subprocess import CompletedProcess

cli_main = import_module("audit_trail.cli.main")


class _FakeProcess:
    def __init__(self) -> None:
        self.terminated = False
        self.killed = False

    def terminate(self) -> None:
        self.terminated = True

    def wait(self, timeout=None):  # noqa: ANN001 - test double
        return 0

    def kill(self) -> None:
        self.killed = True


def test_run_logs_starts_backend_and_webapp(monkeypatch) -> None:
    captured: dict[str, object] = {}
    fake_process = _FakeProcess()

    def fake_popen(command, cwd=None, env=None, **kwargs):
        captured["backend_command"] = command
        captured["backend_cwd"] = cwd
        captured["backend_env"] = env
        captured["backend_kwargs"] = kwargs
        return fake_process

    def fake_run(command, cwd=None, env=None, check=None, **kwargs):
        captured["webapp_command"] = command
        captured["webapp_cwd"] = cwd
        captured["webapp_env"] = env
        captured["webapp_check"] = check
        captured["webapp_kwargs"] = kwargs
        return CompletedProcess(command, 0)

    monkeypatch.setattr(cli_main.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cli_main.subprocess, "run", fake_run)
    monkeypatch.setattr(cli_main, "_wait_for_backend", lambda _url, _backend_process=None, **_kwargs: (True, None))
    monkeypatch.setattr(
        cli_main,
        "load_settings",
        lambda: type(
            "Settings",
            (),
            {
                "backend_url": "http://127.0.0.1:8000",
                "database_url": "sqlite:///./audit_trail.db",
                "project_id": "default",
                "host": "127.0.0.1",
                "port": 8000,
                "web_url": "http://127.0.0.1:3000",
            },
        )(),
    )

    exit_code = cli_main.main(["run", "logs", "--host", "0.0.0.0", "--port", "3001"])

    assert exit_code == 0
    assert captured["backend_command"][:4] == [cli_main.sys.executable, "-m", "uvicorn", "backend.main:app"]
    assert captured["backend_command"][4:] == ["--host", "0.0.0.0", "--port", "3001"]
    assert captured["backend_cwd"] == cli_main.ROOT
    assert captured["backend_env"]["AUDITAGENT_API_URL"] == "http://localhost:3001"
    assert captured["webapp_command"] == ["pnpm", "--filter", "@audit-trail/web", "run", "dev"]
    assert captured["webapp_cwd"] == cli_main.ROOT
    assert captured["webapp_env"]["AUDITAGENT_API_URL"] == "http://localhost:3001"
    assert captured["webapp_env"]["AUDITAGENT_PROJECT_ID"] == "default"
    assert captured["webapp_env"]["NEXT_PUBLIC_AUDITAGENT_PROJECT_ID"] == "default"
    assert fake_process.terminated is True


def test_run_logs_reports_backend_exit_before_ready(monkeypatch) -> None:
    captured: dict[str, object] = {}
    fake_process = _FakeProcess()

    def fake_popen(command, cwd=None, env=None, **kwargs):
        captured["backend_command"] = command
        captured["backend_cwd"] = cwd
        captured["backend_env"] = env
        captured["backend_kwargs"] = kwargs
        return fake_process

    monkeypatch.setattr(cli_main.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cli_main, "_wait_for_backend", lambda _url, _backend_process=None, **_kwargs: (False, "The backend exited before it became ready. Check the backend output above."))
    monkeypatch.setattr(
        cli_main,
        "load_settings",
        lambda: type(
            "Settings",
            (),
            {
                "backend_url": "http://127.0.0.1:8000",
                "database_url": "sqlite:///./audit_trail.db",
                "project_id": "default",
                "host": "127.0.0.1",
                "port": 8000,
                "web_url": "http://127.0.0.1:3000",
            },
        )(),
    )

    exit_code = cli_main.main(["run", "logs"])

    assert exit_code == 1
    assert "backend_command" in captured
    assert fake_process.terminated is True


def test_help_command_prints_cli_help(monkeypatch) -> None:
    messages: list[str] = []
    monkeypatch.setattr(cli_main, "_print_status", messages.append)

    exit_code = cli_main.main(["help"])

    assert exit_code == 0
    assert messages
    assert "Audit Trail CLI" in messages[0]
    assert "run logs" in messages[0]
    assert "init-db" in messages[0]
    assert "doctor" in messages[0]


def test_help_command_prints_sdk_help(monkeypatch) -> None:
    messages: list[str] = []
    monkeypatch.setattr(cli_main, "_print_status", messages.append)

    exit_code = cli_main.main(["help", "sdk"])

    assert exit_code == 0
    assert messages
    assert "Audit Trail SDK" in messages[0]
    assert "AuditTrailDashboardClient" in messages[0]
    assert "wrap(client, tracer=None, cost_calculator=None, provider=None, metadata=None, model=None)" in messages[0]
    assert "close() -> None" in messages[0]
