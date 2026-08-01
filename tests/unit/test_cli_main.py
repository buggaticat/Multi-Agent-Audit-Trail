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
    monkeypatch.setattr(cli_main, "_pnpm_command", lambda: ["corepack", "pnpm"])
    monkeypatch.setattr(cli_main, "_workspace_web_dependencies_ready", lambda _root: True)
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
    assert captured["webapp_command"] == ["corepack", "pnpm", "--filter", "@audit-trail/web", "run", "dev"]
    assert captured["webapp_cwd"] == cli_main.ROOT
    assert captured["webapp_env"]["AUDITAGENT_API_URL"] == "http://localhost:3001"
    assert captured["webapp_env"]["AUDITAGENT_PROJECT_ID"] == "default"
    assert captured["webapp_env"]["NEXT_PUBLIC_AUDIT_TRAIL_PROJECT_ID"] == "default"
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
    monkeypatch.setattr(cli_main, "_workspace_web_dependencies_ready", lambda _root: True)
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


def test_run_logs_bootstraps_missing_workspace_dependencies(monkeypatch, tmp_path) -> None:
    workspace = tmp_path / "repo"
    (workspace / "apps" / "web").mkdir(parents=True)
    (workspace / "pnpm-workspace.yaml").write_text("packages:\n  - apps/*\n", encoding="utf-8")
    (workspace / "apps" / "web" / "package.json").write_text("{}", encoding="utf-8")

    messages: list[str] = []
    calls: list[list[str]] = []
    fake_process = _FakeProcess()

    monkeypatch.setattr(cli_main, "_workspace_root", lambda: workspace)
    monkeypatch.setattr(cli_main, "_print_status", messages.append)
    monkeypatch.setattr(cli_main, "_pnpm_command", lambda: ["corepack", "pnpm"])
    monkeypatch.setattr(
        cli_main.subprocess,
        "Popen",
        lambda *args, **kwargs: fake_process,
    )

    def fake_run(command, cwd=None, env=None, check=None, **kwargs):
        calls.append(command)
        if command[-1] == "install":
            (workspace / "node_modules").mkdir(parents=True, exist_ok=True)
            (workspace / "apps" / "web" / "node_modules").mkdir(parents=True, exist_ok=True)
            return CompletedProcess(command, 0)
        return CompletedProcess(command, 0)

    monkeypatch.setattr(cli_main.subprocess, "run", fake_run)
    monkeypatch.setattr(cli_main, "_wait_for_backend", lambda _url, _backend_process=None, **_kwargs: (True, None))

    exit_code = cli_main.main(["run", "logs"])

    assert exit_code == 0
    assert calls[0][-1] == "install"
    assert calls[-1] == ["corepack", "pnpm", "--filter", "@audit-trail/web", "run", "dev"]
    assert messages
    assert "Bootstrapping them now" in messages[0]


def test_database_flags_work_after_subcommands(monkeypatch) -> None:
    calls: list[dict[str, object]] = []

    def fake_init_database(**kwargs):
        calls.append(kwargs)
        return "sqlite:///tmp.db"

    monkeypatch.setattr(cli_main, "init_database", fake_init_database)
    monkeypatch.setattr(cli_main, "_print_status", lambda _message: None)

    assert cli_main.main(["init-db", "--database-path", "tmp.db"]) == 0
    assert cli_main.main(["doctor", "--database-path", "doctor.db", "--project-id", "project-a", "--quiet"]) == 0

    assert calls[0]["database_path"] == "tmp.db"
    assert calls[1]["database_url"].endswith("doctor.db")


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
    assert "config" in messages[0]
    assert "chatbot-key" in messages[0]
    assert "chatbot-auth-key" in messages[0]


def test_help_command_prints_sdk_help(monkeypatch) -> None:
    messages: list[str] = []
    monkeypatch.setattr(cli_main, "_print_status", messages.append)

    exit_code = cli_main.main(["help", "sdk"])

    assert exit_code == 0
    assert messages
    assert "Audit Trail SDK" in messages[0]
    assert "Public functions from `audit_trail.sdk`:" in messages[0]
    assert "dashboard(" in messages[0]
    assert "wrap(" in messages[0]
    assert "help_text() -> str" in messages[0]
    assert "AuditTrailDashboardClient" not in messages[0]


def test_config_chatbot_key_updates_backend_env_files(monkeypatch, tmp_path) -> None:
    workspace = tmp_path / "repo"
    (workspace / "backend").mkdir(parents=True)
    (workspace / "apps" / "web").mkdir(parents=True)

    root_env = workspace / ".env.local"
    backend_env = workspace / "backend" / ".env.local"
    web_env = workspace / "apps" / "web" / ".env.local"
    root_env.write_text("AUDITAGENT_PROJECT_ID=default\nEXISTING=value\n", encoding="utf-8")
    backend_env.write_text("CHATBOT_API_KEY=old-secret\n", encoding="utf-8")

    messages: list[str] = []
    monkeypatch.setattr(cli_main, "_workspace_root", lambda: workspace)
    monkeypatch.setattr(cli_main, "_print_status", messages.append)

    exit_code = cli_main.main(["config", "chatbot-key", "--value", "chat-secret"])

    assert exit_code == 0
    assert messages
    assert "Stored CHATBOT_API_KEY" in messages[0]
    assert "Restart the backend" in messages[1]
    assert "CHATBOT_API_KEY=chat-secret" in root_env.read_text(encoding="utf-8")
    assert "CHATBOT_API_KEY=chat-secret" in backend_env.read_text(encoding="utf-8")
    assert not web_env.exists()
    assert "AUDITAGENT_PROJECT_ID=default" in root_env.read_text(encoding="utf-8")
    assert "EXISTING=value" in root_env.read_text(encoding="utf-8")


def test_config_chatbot_key_prompts_when_value_missing(monkeypatch, tmp_path) -> None:
    workspace = tmp_path / "repo"
    (workspace / "backend").mkdir(parents=True)
    (workspace / "apps" / "web").mkdir(parents=True)

    monkeypatch.setattr(cli_main, "_workspace_root", lambda: workspace)
    monkeypatch.setattr(cli_main.sys, "stdin", type("TTY", (), {"isatty": lambda self: True})())
    monkeypatch.setattr(cli_main.getpass, "getpass", lambda prompt: "prompt-secret")

    exit_code = cli_main.main(["config", "chatbot-key"])

    assert exit_code == 0
    assert "CHATBOT_API_KEY=prompt-secret" in (workspace / ".env.local").read_text(encoding="utf-8")


def test_config_chatbot_auth_key_updates_workspace_env_files(monkeypatch, tmp_path) -> None:
    workspace = tmp_path / "repo"
    (workspace / "backend").mkdir(parents=True)
    (workspace / "apps" / "web").mkdir(parents=True)

    root_env = workspace / ".env.local"
    backend_env = workspace / "backend" / ".env.local"
    web_env = workspace / "apps" / "web" / ".env.local"

    messages: list[str] = []
    monkeypatch.setattr(cli_main, "_workspace_root", lambda: workspace)
    monkeypatch.setattr(cli_main, "_print_status", messages.append)

    exit_code = cli_main.main(["config", "chatbot-auth-key", "--value", "auth-secret"])

    assert exit_code == 0
    assert messages
    assert "Stored CHATBOT_AUTH_KEY" in messages[0]
    assert "CHATBOT_AUTH_KEY=auth-secret" in root_env.read_text(encoding="utf-8")
    assert "CHATBOT_AUTH_KEY=auth-secret" in backend_env.read_text(encoding="utf-8")
    assert "CHATBOT_AUTH_KEY=auth-secret" in web_env.read_text(encoding="utf-8")
