import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.core.config import Settings
from app.main import app
from app.models.schemas import MessageRequest
from app.services.gateway import Gateway
from app.services.privacy_guard import PrivateDataDetected


class SpyProvider:
    name = "spy"

    def __init__(self, reply="Acknowledged."):
        self.calls = 0
        self.reply = reply

    def process(self, message, mode):
        self.calls += 1
        return self.reply


@pytest.mark.parametrize("message,category", [
    ("Contact Ravi Kumar at 98765 43210.", "PERSON"),
    ("UAN is 100012345678.", "PF_ACCOUNT"),
    ("Password is secret123.", "PRIVATE_INFO"),
    ("Home address: 12 Example Road.", "ADDRESS"),
    ("Date of birth: 12/05/1990.", "DATE_OF_BIRTH"),
    ("Diagnosis: sample condition.", "PRIVATE_INFO"),
    ("Please discuss the customer's medical history.", "PRIVATE_INFO"),
    ("Please review the bank account.", "PRIVATE_INFO"),
])
def test_block_mode_never_calls_provider(message, category):
    spy = SpyProvider()
    gateway = Gateway(settings=Settings(privacy_mode="block", provider="mock"), provider=spy)
    with pytest.raises(PrivateDataDetected) as error:
        gateway.run(MessageRequest(message=message), True)
    assert category in error.value.categories
    assert spy.calls == 0


def test_block_warning_contains_no_private_values(monkeypatch):
    spy = SpyProvider()
    gateway = Gateway(settings=Settings(privacy_mode="block", provider="mock"), provider=spy)
    monkeypatch.setattr(routes, "gateway", gateway)
    response = TestClient(app).post("/api/process", json={"message": "Password is secret123."})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PRIVATE_DATA_BLOCKED"
    assert "secret123" not in response.text
    assert "final_response" not in response.text
    assert spy.calls == 0
    preview = TestClient(app).post("/api/anonymize", json={"message": "Password is secret123."})
    assert preview.status_code == 422
    assert "secret123" not in preview.text


def test_clean_input_can_be_processed():
    spy = SpyProvider()
    gateway = Gateway(settings=Settings(privacy_mode="block", provider="mock"), provider=spy)
    assert gateway.run(MessageRequest(message="Please provide an update."), True).final_response == "Acknowledged."
    assert spy.calls == 1


def test_private_ai_output_is_withheld(monkeypatch):
    spy = SpyProvider("Password is secret123.")
    gateway = Gateway(settings=Settings(privacy_mode="block", provider="mock"), provider=spy)
    monkeypatch.setattr(routes, "gateway", gateway)
    response = TestClient(app).post("/api/process", json={"message": "Please provide an update."})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PRIVATE_OUTPUT_BLOCKED"
    assert "secret123" not in response.text
    assert "final_response" not in response.text
    assert spy.calls == 1


def test_preflight_warns_without_calling_ai(monkeypatch):
    spy = SpyProvider()
    gateway = Gateway(settings=Settings(privacy_mode="block", provider="mock"), provider=spy)
    monkeypatch.setattr(routes, "gateway", gateway)
    client = TestClient(app)
    blocked = client.post("/api/preflight", json={"message": "Password is secret123."})
    assert blocked.json()["allowed"] is False
    assert blocked.json()["categories"] == ["PRIVATE_INFO"]
    assert "secret123" not in blocked.text
    clean = client.post("/api/preflight", json={"message": "Please provide an update."})
    assert clean.json() == {"allowed": True, "categories": []}
    assert spy.calls == 0


def test_ai_privacy_warning_withholds_entire_reply(monkeypatch):
    spy = SpyProvider("Some text [PRIVACY_WARNING] secret123")
    gateway = Gateway(settings=Settings(privacy_mode="block", provider="mock"), provider=spy)
    monkeypatch.setattr(routes, "gateway", gateway)
    response = TestClient(app).post("/api/process", json={"message": "Please provide an update."})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PRIVATE_AI_WARNING"
    assert "secret123" not in response.text
    assert "final_response" not in response.text
    assert spy.calls == 1
