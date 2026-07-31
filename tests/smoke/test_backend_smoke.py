from backend.main import app, health


def test_backend_smoke_exposes_expected_routes():
    paths = set(app.openapi()["paths"].keys())

    assert app.title == "AuditAgent API"
    assert app.version == "0.1.0"
    assert health() == {"status": "ok"}
    assert "/health" in paths
    assert "/api/ingest" in paths
    assert "/api/chat/query" in paths
    assert "/api/chat/history" in paths
    assert "/api/logs" in paths
    assert "/api/dashboard" in paths
