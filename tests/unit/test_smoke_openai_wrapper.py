from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

SCRIPT_PATH = Path(__file__).resolve().parents[2] / "scripts" / "smoke_openai_wrapper.py"


def _load_script_module():
    spec = spec_from_file_location("smoke_openai_wrapper_test", SCRIPT_PATH)
    module = module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_smoke_script_runs_with_mocked_dependencies(monkeypatch, capsys) -> None:
    module = _load_script_module()
    calls: dict[str, object] = {}

    monkeypatch.setenv("OPENAI_API_KEY", "openai-test")
    monkeypatch.setenv("AUDITAGENT_INGEST_KEY", "audit-test")
    monkeypatch.setenv("AUDITAGENT_PROJECT_ID", "project-a")
    monkeypatch.setenv("AUDITAGENT_API_URL", "http://localhost:8000")
    monkeypatch.setenv("SMOKE_TEST_MODEL", "gpt-test")

    class FakeOpenAI:
        def __init__(self) -> None:
            self.responses = SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(output_text="Hello from smoke test.")
            )

    def fake_configure(**kwargs):
        calls["configure"] = kwargs

    def fake_flush(timeout: float):
        calls["flush_timeout"] = timeout
        return True

    def fake_shutdown():
        calls["shutdown"] = True

    def fake_wrap(client):
        calls["wrap_client_type"] = type(client).__name__
        return client

    monkeypatch.setattr(module, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(module, "configure", fake_configure)
    monkeypatch.setattr(module, "flush", fake_flush)
    monkeypatch.setattr(module, "shutdown", fake_shutdown)
    monkeypatch.setattr(module, "wrap", fake_wrap)

    exit_code = module.main()
    output = capsys.readouterr().out

    assert exit_code == 0
    assert "Assistant:" in output
    assert "Hello from smoke test." in output
    assert calls["configure"] == {
        "api_key": "audit-test",
        "project_id": "project-a",
        "backend_url": "http://localhost:8000",
    }
    assert calls["wrap_client_type"] == "FakeOpenAI"
    assert calls["flush_timeout"] == 10.0
    assert calls["shutdown"] is True
