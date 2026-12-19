"""End-to-end backend tests for MemoryRAG API, isolation, temporal updates,
contradictions, graph sync, deletion cascade, consolidation, and evaluation."""

import os
import tempfile
import uuid

import pytest
from fastapi.testclient import TestClient

# Point DB to an isolated temp SQLite file before importing app
_tmp_db = os.path.join(tempfile.gettempdir(), f"memoryrag_test_{uuid.uuid4().hex}.db")
os.environ["DATABASE_URL"] = ""
os.environ["SQLITE_FALLBACK_URL"] = f"sqlite:///{_tmp_db}"
os.environ["SEED_DEMO_ACCOUNT"] = "true"
os.environ["LLM_PROVIDER"] = "mock"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    if os.path.exists(_tmp_db):
        try:
            os.remove(_tmp_db)
        except OSError:
            pass


def _register(client: TestClient, email: str, password: str = "StrongPass123!"):
    resp = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": "Test User"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["success"] is True
    assert body["meta"]["has_mocked_services"] is True
    return body["data"]["access_token"], body["data"]["user"]["id"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_reports_honest_mock_status(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["success"] is True
    assert body["data"]["has_mocked_services"] is True
    integrations = body["data"]["integrations"]
    assert integrations["llm"]["mode"] == "mock"
    assert integrations["vector_store"]["mode"] == "mock"
    assert integrations["graph_store"]["mode"] == "mock"


def test_demo_login_accepts_internal_local_email(client: TestClient):
    r = client.post(
        "/api/auth/login",
        json={"email": "demo@memoryrag.local", "password": "MemoryRAG2026!"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["user"]["email"] == "demo@memoryrag.local"


def test_protected_routes_require_jwt(client: TestClient):
    for path in ["/api/auth/me", "/api/conversations", "/api/memories", "/api/graph", "/api/analytics/overview", "/api/settings"]:
        assert client.get(path).status_code == 401


def test_full_memory_loop_cross_conversation_and_temporal(client: TestClient):
    token, _ = _register(client, f"u_{uuid.uuid4().hex[:8]}@example.com")
    hdr = _headers(token)

    # Day 1: CCTV project
    r1 = client.post(
        "/api/chat",
        headers=hdr,
        json={"message": "I am building a CCTV analytics project using YOLOv8 and OpenCV."},
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()["data"]
    conv1_id = d1["conversation"]["id"]
    assert len(d1["extraction"]["extracted"]) >= 1
    assert d1["llm_mode"] == "mock"

    # Day 30: Continue in a BRAND NEW conversation
    r2 = client.post(
        "/api/chat",
        headers=hdr,
        json={"message": "Let's continue my CCTV project."},
    )
    assert r2.status_code == 200
    d2 = r2.json()["data"]
    assert d2["conversation"]["id"] != conv1_id
    used = d2["assistant_message"]["memories_used"]
    assert any("CCTV" in m["content"] or "YOLOv8" in m["content"] for m in used)
    assert used[0]["source_conversation_id"] == conv1_id

    # January: Java preference -> March: switched to C++
    r3 = client.post(
        "/api/chat",
        headers=hdr,
        json={"message": "I use Java for competitive programming contests."},
    )
    assert r3.status_code == 200
    r4 = client.post(
        "/api/chat",
        headers=hdr,
        json={"message": "I've switched to C++ for competitive programming."},
    )
    assert r4.status_code == 200
    assert len(r4.json()["data"]["extraction"]["superseded_ids"]) >= 1

    mems = client.get("/api/memories", headers=hdr).json()["data"]["memories"]
    java_m = [m for m in mems if "Java" in m["content"]]
    cpp_m = [m for m in mems if "C++" in m["content"]]
    assert java_m and java_m[0]["status"] == "historical"
    assert cpp_m and cpp_m[0]["status"] == "current"


def test_user_isolation_and_delete_cascade(client: TestClient):
    t1, _ = _register(client, f"iso1_{uuid.uuid4().hex[:8]}@example.com")
    t2, _ = _register(client, f"iso2_{uuid.uuid4().hex[:8]}@example.com")

    c1 = client.post(
        "/api/memories",
        headers=_headers(t1),
        json={"content": "Private secret project Alpha uses Rust.", "category": "project", "entities": ["Alpha", "Rust"]},
    )
    assert c1.status_code == 201
    mid = c1.json()["data"]["memory"]["memory_id"]

    # User 2 cannot read, update, delete, or search User 1's memory
    assert client.get(f"/api/memories/{mid}", headers=_headers(t2)).status_code == 404
    assert client.delete(f"/api/memories/{mid}", headers=_headers(t2)).status_code == 404
    s2 = client.post("/api/memories/search", headers=_headers(t2), json={"query": "Alpha Rust"}).json()["data"]["memories"]
    assert all(m["memory_id"] != mid for m in s2)

    # User 1 graph contains Alpha, then delete removes it cleanly
    g_before = client.get("/api/graph", headers=_headers(t1)).json()["data"]["nodes"]
    assert any(n["label"] == "Alpha" for n in g_before)
    assert client.delete(f"/api/memories/{mid}", headers=_headers(t1)).status_code == 200
    g_after = client.get("/api/graph", headers=_headers(t1)).json()["data"]["nodes"]
    assert all(n["label"] != "Alpha" for n in g_after)


def test_contradiction_detection_and_resolution(client: TestClient):
    token, _ = _register(client, f"con_{uuid.uuid4().hex[:8]}@example.com")
    hdr = _headers(token)

    client.post(
        "/api/memories",
        headers=hdr,
        json={"content": "Prefers PostgreSQL as the primary database.", "category": "preference", "entities": ["PostgreSQL"], "topic_key": "database_choice"},
    )
    client.post(
        "/api/memories",
        headers=hdr,
        json={"content": "Prefers MongoDB as the primary database.", "category": "preference", "entities": ["MongoDB"], "topic_key": "database_choice"},
    )
    contras = client.get("/api/contradictions", headers=hdr).json()["data"]["contradictions"]
    assert len(contras) >= 1
    cid = contras[0]["id"]
    res = client.post(f"/api/contradictions/{cid}/resolve", headers=hdr, json={"action": "accept_new", "note": "Migrated"})
    assert res.status_code == 200
    assert res.json()["data"]["status"] == "resolved_accept_new"


def test_settings_never_expose_api_keys_and_persist(client: TestClient):
    token, _ = _register(client, f"set_{uuid.uuid4().hex[:8]}@example.com")
    hdr = _headers(token)

    upd = client.put("/api/settings", headers=hdr, json={"top_k": 5, "similarity_threshold": 0.25})
    assert upd.status_code == 200
    got = client.get("/api/settings", headers=hdr).json()["data"]
    assert got["preferences"]["top_k"] == 5
    assert got["preferences"]["similarity_threshold"] == 0.25
    assert "gemini_api_key" not in str(got).lower()
    assert "openai_api_key" not in str(got).lower()


def test_evaluation_module_runs_live_and_reports_metrics(client: TestClient):
    token, _ = _register(client, f"eval_{uuid.uuid4().hex[:8]}@example.com")
    hdr = _headers(token)

    r = client.post("/api/evaluation/run", headers=hdr)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["dataset_size"] >= 4
    assert "precision" in data["metrics_memoryrag"]
    assert "recall" in data["metrics_vector_only"]
    assert data["metrics_memoryrag"]["contradiction_accuracy"] >= 0.5
    latest = client.get("/api/evaluation/latest", headers=hdr).json()["data"]["latest"]
    assert latest["id"] == data["id"]


def test_streaming_chat_sse(client: TestClient):
    token, _ = _register(client, f"sse_{uuid.uuid4().hex[:8]}@example.com")
    with client.stream(
        "POST",
        "/api/chat",
        headers=_headers(token),
        json={"message": "I prefer FastAPI for Python backend APIs.", "stream": True},
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
        assert "event: meta" in body
        assert "event: token" in body
        assert "event: done" in body
