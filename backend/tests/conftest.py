"""Keep tests independent of the developer's provider configuration."""
import pytest

from app.api import routes
from app.core.config import Settings
from app.services import gateway
from app.services import ai_service
from app.services.usage_monitor import UsageStore
from app.services.intelligence_store import IntelligenceStore


@pytest.fixture(autouse=True)
def local_test_provider(monkeypatch, tmp_path):
    default_path = Settings().intelligence_file
    monkeypatch.setattr(gateway, "IntelligenceStore", lambda path: IntelligenceStore(
        str(tmp_path / "intelligence.sqlite3") if path == default_path else path))
    settings = Settings(privacy_mode="mask", provider="mock", gemini_key="", aliases_file="")
    monkeypatch.setattr(gateway, "Settings", lambda: settings)
    monkeypatch.setattr(routes, "gateway", gateway.Gateway(settings=settings))
    store = UsageStore(tmp_path / "usage.sqlite3")
    monkeypatch.setattr(routes, "usage_store", store)
    monkeypatch.setattr(ai_service, "usage_store", store)
