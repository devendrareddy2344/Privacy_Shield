"""Keep tests independent of the developer's provider configuration."""
import pytest

from app.api import routes
from app.core.config import Settings
from app.services import gateway


@pytest.fixture(autouse=True)
def local_test_provider(monkeypatch):
    settings = Settings(provider="mock", gemini_key="", aliases_file="")
    monkeypatch.setattr(gateway, "Settings", lambda: settings)
    monkeypatch.setattr(routes, "gateway", gateway.Gateway(settings=settings))
