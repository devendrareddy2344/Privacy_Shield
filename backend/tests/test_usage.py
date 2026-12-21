import sqlite3
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.core.config import Settings
from app.main import app
from app.services import ai_service
from app.services.ai_service import GeminiAI, ProviderError
from app.services.privacy_guard import ProtectedMessage
from app.services.usage_monitor import UsageStore


def test_usage_aggregates_and_model_isolation(tmp_path, monkeypatch):
    store = UsageStore(tmp_path / "usage.sqlite3")
    now = int(time.time())
    store.record("model-a", now - 10, True, 200, 12, 8)
    store.record("model-a", now - 5, False, 429)
    store.record("model-b", now - 5, True, 200, 100, 100)
    monkeypatch.setenv("GEMINI_RPM_LIMIT", "20")
    report = store.summary("model-a", 7, now)
    assert report["period"]["requests"] == 2
    assert report["period"]["errors"] == report["period"]["rate_limited"] == 1
    assert report["period"]["input_tokens"] == 12
    assert report["period"]["input_reports"] == 1
    assert report["minute"]["requests"] == 2
    assert report["limits"]["rpm"] == 20
    assert len(report["daily"]) == 7


def test_usage_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(routes, "usage_store", UsageStore(tmp_path / "usage.sqlite3"))
    client = TestClient(app)
    assert client.get("/api/usage?days=7").json()["period"]["requests"] == 0
    assert client.get("/api/usage?days=2").status_code == 400


@pytest.mark.parametrize("status", [200, 429])
def test_provider_records_only_metadata(monkeypatch, tmp_path, status):
    path = tmp_path / "usage.sqlite3"
    store = UsageStore(path)
    monkeypatch.setattr(ai_service, "usage_store", store)
    client_type = httpx.Client

    def handle(request):
        return httpx.Response(status, json={
            "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 4},
            "candidates": [{"content": {"parts": [{"text": "Hello [PERSON_1]"}]}}],
        })

    monkeypatch.setattr(ai_service.httpx, "Client",
                        lambda **kwargs: client_type(transport=httpx.MockTransport(handle)))
    provider = GeminiAI(Settings(privacy_mode="mask", provider="gemini", gemini_key="secret-key", gemini_model="test-model"))
    if status == 200:
        assert provider.process(ProtectedMessage("Contact [PERSON_1]."), "reply")
    else:
        with pytest.raises(ProviderError):
            provider.process(ProtectedMessage("Contact [PERSON_1]."), "reply")
    report = store.summary("test-model", 1)
    assert report["period"]["requests"] == 1
    assert report["period"]["rate_limited"] == int(status == 429)
    assert report["period"]["input_tokens"] == (9 if status == 200 else 0)
    with sqlite3.connect(path) as db:
        dump = "\n".join(db.iterdump())
    assert "secret-key" not in dump
    assert "Contact" not in dump
