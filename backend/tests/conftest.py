"""Keep tests independent of the developer's provider configuration."""
import pytest

from app.api import routes
from app.core.config import Settings
from app.services import gateway
from app.services import ai_service
from app.services.usage_monitor import UsageStore


@pytest.fixture(autouse=True)
def local_test_provider(monkeypatch, tmp_path):
    settings = Settings(provider="mock", gemini_key="", aliases_file="")
    monkeypatch.setattr(gateway, "Settings", lambda: settings)
    monkeypatch.setattr(routes, "gateway", gateway.Gateway(settings=settings))
    store = UsageStore(tmp_path / "usage.sqlite3")
    monkeypatch.setattr(routes, "usage_store", store)
    monkeypatch.setattr(ai_service, "usage_store", store)
