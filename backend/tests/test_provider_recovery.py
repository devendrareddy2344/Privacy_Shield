import httpx
import pytest

from app.core.config import Settings
from app.services import ai_service
from app.services.ai_service import GeminiAI, ProviderError
from app.services.privacy_guard import ProtectedMessage
from app.services.usage_monitor import UsageStore


@pytest.mark.parametrize(("statuses", "expected"), [
    ([503, 200], None),
    ([503, 503], "AI_UPSTREAM_UNAVAILABLE"),
    ([429], "AI_RATE_LIMITED"),
    ([403], "AI_CONFIGURATION_ERROR"),
    ([404], "AI_MODEL_UNAVAILABLE"),
])
def test_provider_recovery_records_each_attempt(monkeypatch, tmp_path, statuses, expected):
    attempts = []
    client_type = httpx.Client
    store = UsageStore(tmp_path / "usage.sqlite3")
    monkeypatch.setattr(ai_service, "usage_store", store)
    monkeypatch.setattr(ai_service.time, "sleep", lambda _: None)

    def handle(request):
        status = statuses[len(attempts)]
        attempts.append(status)
        return httpx.Response(status, json={
            "candidates": [{"content": {"parts": [{"text": "Hello [PERSON_1]."}]}}]
        })

    monkeypatch.setattr(ai_service.httpx, "Client",
                        lambda **kwargs: client_type(transport=httpx.MockTransport(handle)))
    provider = GeminiAI(Settings(provider="gemini", gemini_key="test", gemini_model="test-model"))
    if expected:
        with pytest.raises(ProviderError) as error:
            provider.process(ProtectedMessage("Contact [PERSON_1]."), "reply")
        assert error.value.code == expected
    else:
        assert provider.process(ProtectedMessage("Contact [PERSON_1]."), "reply") == "Hello [PERSON_1]."
    assert attempts == statuses
    assert store.summary("test-model", 1)["period"]["requests"] == len(statuses)
